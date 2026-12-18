# وضعیت اجرای Arena — دانه ۰٫۲

تاریخ اجرا: ۱۴۰۵/۰۹/۲۷ (۲۰۲۶-۱۲-۱۸ UTC)

## مبنای تأییدشده

- فایل خوانده‌شده فقط `daneh-0.2-source-for-arena.zip` با شناسهٔ مشخص‌شده در Drive بود؛ هیچ نوشتن یا خواندن دیگری در Drive انجام نشد.
- SHA-256 بایت‌های دانلودشده: `144126080e075d96fe78be41256adbe6c4553a3909fdd7417151b89c5fdae6c8`.
- استخراج پس از رد مسیرهای ناامن، symlink و اعضای غیرعادی انجام شد. `pyproject.toml` نسخهٔ `konkoor-mcp 0.2.0` را نشان می‌دهد.
- commit مبنای دست‌نخورده: `42f3941444d46ad090fd8aabb32cf7f726b03eaf`.
- دستورهای مبنا: `uv sync --locked --extra test` و `uv run pytest -q tests/test_system.py`؛ نتیجه: **17 passed**.
- کلاینت واقعی stdio MCP: initialize، فهرست ۲۴ ابزار و `progress → practice → submit` موفق بود.
- demo وب: صفحهٔ RTL و `/action` با وضعیت زنده موفق بود.

## محدودیت‌های صریح

- **BLOCKED — بانک خصوصی و پوشش واقعی زیست/شیمی/فیزیک/ریاضی:** در ZIP منتقل نشده‌اند. شمارش‌های بعدی فقط بانک محلی و نمونهٔ ساختگی را توصیف می‌کنند و درصد پوشش واقعی یا اثر یادگیری ادعا نمی‌کنند.
- **BLOCKED — آزمون‌های وابسته به دادهٔ خصوصی:** فایل‌ها موجود نیستند؛ PASS برای آنها ادعا نمی‌شود.
- **BLOCKED — automation مرورگر گرافیکی:** در بررسی اولیه chromium/firefox نصب نیست. تست واقعی HTTP و کلاینت MCP انجام می‌شود، ولی جایگزین ادعا نمی‌شود.
- کلید API و دادهٔ واقعی وارد سورس، commit یا لاگ نمی‌شود.

## checkpoint ۱ — import، شواهد و پوشش

- انتشار اکنون علاوه بر `Pack.reviewed` به `reviewed=true` و `key_verified=true` برای **هر سؤال** نیاز دارد؛ استخراج و cache همیشه هر دو را false برمی‌گرداند.
- شناسه‌های طولانی بدون truncate و برخورد هش می‌شوند؛ cache استخراج نسخه‌دار و مرتب شده است و correction کش صفحهٔ وابسته را invalid می‌کند.
- تست‌های مصنوعی ادامهٔ extraction و OCR پس از خطا و ادامهٔ `scan-folder` پس از PDF خراب را پاس کرده‌اند.
- کارنامه `independent`، `assisted` و `guesses` را جدا گزارش می‌کند؛ کمک و حدس FSRS/بازخورد دارند ولی شمارنده و به‌روزرسانی تسلط مستقل را افزایش نمی‌دهند.
- `study.coverage()` شمارش محلی چهار درس را می‌دهد و `coverage_percent=null` و وضعیت دادهٔ واقعی را صریح نگه می‌دارد.
- آخرین اجرای این مرحله: `uv run pytest -q` → **27 passed**.

## checkpoint ۲ — چرخه‌های پایدار A/B و FSRS

- checkpoint قبلی: `485a32e51ddc5972d86c381b570ffc6d27977ede`.
- جدول `cycles` با migration ایدمپوتنت به `user_version=3` اضافه شد؛ وضعیت، جلسه، ضعف، سؤال‌های حذف‌شده و revision پس از connection/reload تازه حفظ می‌شوند.
- مسیر A: درس → تمرین → آزمون، بدون diagnostic اولیه. مسیر B: diagnostic بدون راهنما → ضعف و repair → سنجش مستقل با سؤال متفاوت.
- حدس در سنجش مستقل، retry با حذف همهٔ سؤال‌های قبلی را لازم می‌کند؛ نبود سؤال متفاوت خطای صریح بانک می‌دهد.
- تست ساعت کنترل‌شده انتخاب را یک ثانیه قبل و دقیقاً در `due` بررسی می‌کند.
- آخرین اجرا: `uv run pytest -q` → **31 passed**.

## checkpoint ۳ — MCP/UI مشترک و DOM E2E

- checkpoint قبلی: `f23f9b276b8c376c584ea9eec23e4efad1571f90`.
- ابزار‌های `coverage`, `cycle_start`, `cycle_status` و `cycle_advance` به MCP و معادل‌های `/action` اضافه شدند. تست هم‌زمان HTTP واقعی و کلاینت stdio واقعی روی یک پایگاه، چرخه و revision مشترک را تأیید کرد.
- UI متن ساختگی ۷۳ تست/۱۴ درس را حذف و شمارش زندهٔ ۶ تست/۳ درس را نشان می‌دهد؛ تب چرخه، پوشش چهار درس، جداسازی کارنامه و وضعیت مربی اضافه شد.
- نبود کلید/مدل با mock ضدشبکه تست شد: راهنمای محلی برمی‌گردد و هیچ درخواست HTTP ارسال نمی‌شود.
- `uv run pytest -q` → **33 passed**. بررسی `node --check` نیز پاس است.
- `uv run npm run test:ui` بعد از `npm ci` → **PASS** برای RTL، شمارش زنده، پوشش و کل چرخهٔ B روی jsdom + HTTP واقعی؛ تشخیصی `demo.q0` و مستقل `demo.q1`.
- **هنوز BLOCKED:** این jsdom است، نه chromium/firefox؛ automation مرورگر گرافیکی انجام نشده و ادعای آن نمی‌شود.

## checkpoint ۴ — ارزیابی سیاست و مسیر بعدی

- checkpoint قبلی: `334c77496d46ab32866bcb0257ef97ea43b36817`.
- `policy.difficulty_utility` مشترک بین انتخاب واقعی و evaluation است؛ baseline دشواری ثابت ۳ با common random numbers و seed ثابت مقایسه شد.
- سطح ضعیف: میانگین دشواری 1.1826 در برابر 3؛ gap برابر 0.1028 در برابر 0.3912. تفاوت paired مقدار Brier فقط +0.0008 با CI۹۵ [-0.0119, 0.0134] است، بنابراین نتیجهٔ Brier نامقطعی است.
- گزارش کامل: `docs/policy-evaluation.json` و `docs/policy-evaluation.fa.md`؛ `real_world_effect=null` و اطمینان `LOW_SYNTHETIC_ONLY`.
- شروع چرخه اکنون needs را از `study.priorities` اجرا می‌کند و نمی‌تواند پیش‌نیاز را دور بزند. تست‌ها weight ماز را تا `next_move` و plan و سؤال due را تا repair/retry دنبال می‌کنند.
- آخرین اجرا: `uv run pytest -q` → **38 passed**؛ DOM E2E و `node --check` نیز PASS.

## checkpoint ۵ — نصب تکرارپذیر و اعتبارسنجی clean-room

- checkpoint قبلی: `d45716e03a0af334381c87748413358b4aa5114a`.
- `install.py` اکنون `uv==0.14.0` را در `.uv-tool` پین و `uv sync --locked` را اجرا می‌کند. حالت عادی در source-only archive پیش از هر نوشتن یا دانلود بانک، **BLOCKED** می‌شود.
- اجرای واقعی `python install.py --demo --test` موفق بود. در کپی تازهٔ `/tmp/daneh-final-clean` بدون محیط‌های قبلی نیز نصب از صفر، ساخت demo و config بدون secret موفق بود.
- نتیجهٔ همان کپی تازه: **40 passed**، `npm ci` موفق، DOM E2E مسیر B موفق، compileall موفق، گزارش سیاست byte-for-byte تعیین‌پذیر و کلاینت واقعی MCP با **28 ابزار** موفق.
- benchmark کاملاً synthetic: ۱۰۰۰۰۰ سؤال در 5.59s و ۱۰۰۰۰ صفحه در 3.15s؛ این زمان‌ها و تعداد، بانک یا پوشش واقعی را اثبات نمی‌کنند.

## ماتریس تحویل

| بخش | وضعیت | شواهد و محدودیت |
|---|---|---|
| ۱. import و سؤال/کلید | **کد DONE / دادهٔ واقعی BLOCKED** | ادامهٔ PDF/OCR/extraction، تأیید دوتایی هر سؤال و تست PDF خراب پاس است؛ بانک خصوصی وجود ندارد. |
| پوشش چهار درس | **شمارش محلی DONE / درصد واقعی BLOCKED** | demo فقط زیست ۳ درس و ۶ تست دارد؛ شیمی/فیزیک/ریاضی رکورد محلی ندارند. `coverage_percent=null`. |
| ۲. چرخهٔ A/B | **DONE با fixture ساختگی** | هر دو مسیر، reload/revision، جداسازی کمک، retry و FSRS با ساعت کنترل‌شده تست شده‌اند. |
| ۳. انتخاب سؤال و مسیر بعدی | **evaluation synthetic DONE / اعتبار بیرونی BLOCKED** | baseline و paired CI گزارش شده؛ اطمینان پایین و `real_world_effect=null`. پیش‌نیاز، due و ماز به next_move وصل است. |
| ۴. MCP و UI | **HTTP/MCP و DOM E2E DONE / مرورگر گرافیکی BLOCKED** | وضعیت مشترک واقعی، RTL و مربی بدون کلید تست شده؛ jsdom جای chromium/firefox نیست. |
| ۵. نصب و تحویل | **DONE برای source+demo** | نصب clean-room، ۴۰ تست، ۲۸ ابزار MCP و DOM E2E پاس است؛ آزمون‌های وابسته به دادهٔ خصوصی اجرا نشده‌اند. |

## الزامات دادهٔ واقعی برای تکمیل موارد BLOCKED

1. انتقال صریح و مجاز از طرف مالک برای منبع‌ها و کلیدهای بازبینی‌شدهٔ هر چهار درس؛ تا آن زمان هیچ فایل دیگری از Drive خوانده نمی‌شود.
2. نگاشت نسخه‌دار مباحث به سرفصل رسمی/بودجه و fixtureهای قابل‌انتشار برای آزمون‌های وابسته.
3. پاسخ‌های مستقل کافی و پروتکل holdout برای ارزیابی بیرونی؛ simulation فعلی جای آن را نمی‌گیرد.
4. برای بستن محدودیت رابط، اجرای همان `tests/ui_smoke.mjs` در chromium/firefox واقعی با automation مجاز؛ نتیجهٔ jsdom به‌عنوان مرورگر واقعی ثبت نمی‌شود.

## دستورهای اجرا

```bash
cd /home/user/game/daneh
uv sync --locked --extra test
uv run pytest -q
npm ci
uv run npm run test:ui
uv run python tests/replay.py --output docs/policy-evaluation.json
python install.py --demo --test
```

برای پیش‌نمایش فقط با دادهٔ ساختگی و در sandbox مورد اعتماد:

```bash
KONKOOR_HOME="$PWD/demo-data" KONKOOR_PREVIEW=1 \
  uv run konkoor web --host 0.0.0.0 --port 8765
```

SHA هر checkpoint با `git log --oneline -- daneh` قابل بازبینی است. هیچ push، PR، merge، release یا عملیات نوشتن در Drive انجام نشده است. گام بعدی فقط پس از رفع صریح محدودیت داده/مرورگر توسط مالک انجام می‌شود؛ در حال حاضر موارد BLOCKED بالا باز می‌مانند.
