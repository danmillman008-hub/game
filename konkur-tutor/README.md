# konkur-tutor — اکوسیستم یادگیری تطبیقی برای کنکور

یک «harness یادگیری» agent-native برای کنکور سراسری، ساخته‌شده با آنالیز
ریپوهای متن‌باز (DeepTutor، LearnHarness، OpenHarness، tutor-mcp، learn-shell، Gramophone)
وهای آزمایشگاهی — خلاصهٔ کامل در `docs/RESEARCH-ANALYSIS.md`.

## شروع سریع
```bash
cd konkur-tutor
python3 -m unittest discover -s tests        # تست‌ها (۶۳ تست)
python3 -m tutor.cli --root .                  # واسط خط فرمان (help) — دستور dashboard هم dashبورد HTML می‌سازد
python3 -m tutor.mcp_server --root .           # سرور MCP (۲۵ tool، برای اتصال به هر MCP client)
```
بانک سؤال با ۱۶ سؤال seed (`knowledge/konkur-tajrobi/questions/seed.jsonl`) شروع می‌شود
و با arrival منابع واقعی (Monta paste / دفترچه‌های کنکور) پر می‌شود.
Python 3.10+، فقط کتابخانهٔ استاندارد — نیازی به نصب هیچ پکیجی نیست.

## استفاده با من در این چت
1. هر جلسه بگو «بریم»؛ من `get_learner_brief` را می‌گیرم و برنامهٔ امروز را نشان می‌دهم.
2. ترتیب جلسه: مرور → تدریس → تمرین → (در فاز ۳) آزمون جامع.
3. هر جواب با `record_answer` ثبت می‌شود (BKT + SRS + flow به‌روز می‌شوند).


## برنامهٔ مبنا: «چتر نجات» (Google Drive، از ۱ آذر ۱۴۰۵)
برنامهٔ konkur-tutor بر اساس اپ «چتر نجات» است که از ۱ آذر ۱۴۰۵ شروع شده:
- `config.json → program` — شروع 2026-11-22 (۱ آذر)، ماه‌های آبان تا اسفند با milestoneهای ۱ و ۱۵ هر ماه، ۶۰ فصل / ۱۸۰ bài.
- فازها روی milestoneها لنگر خورده‌اند: فاز ۱ تا ۱۵ دی ۱۴۰۵، فاز ۲ تا ۱۵ اسفند، فاز ۳ تا کنکور.
- ریتم هفتگی چتر نجات: **شنبه** تمرین ترکیبی زیست+ریاضی (۸ ساعت / ~۷۰ تست — بلوک `practice_combined`)، **جمعه** آزمون جامع هفتگی (در فاز ۳).
- rutine روزانه: بلوک‌های ۳ روزهٔ متناوب (ریاضی+زیست دوازدهم → فیزیک+شیمی دوازدهم → پایه...), «اول درس بعد تست همان روز، هر روز مرور ۳ روز اخیر».
- منابع خام در `knowledge/konkur-tajrobi/raw/` (فایل curriculum v12، برنامهٔ آزمون‌ها، rutine روزانه، PDF برنامهٔ ۱ آذر) و خلاصهٔ ساختاریافته در `knowledge/konkur-tajrobi/chatr-nejat.json`.
- تست‌های `tests/test_chatr_nejat.py` این لنگرها را قفل می‌کنند + اسکن glitch (حروف CJK و کلمات لاتین ناخواسته) روی کد و داده.

## منابع (گام بعدی)
- **سایت بانک سؤال (مثل «منتها»):** من هرگز وارد اکانت شما نمی‌شوم و پسورد را نمی‌گیرم.
  خودتان لاگین کنید، متن سؤال + گزینه‌ها + پاسخ را کپی کنید و اینجا پیست کنید یا در فایل بگذارید؛
  با `ingest_text` ذخیره می‌شود و با `prompts/quiz-gen-fa.md` به بانک سؤال تبدیل می‌شود.
- **کتاب / PDF اسکن‌شده:** فایل را در این workspace (یا Google Drive متصل) بگذارید؛
  صفحات را یکی‌یکی می‌خوانم؛ یا متن PDF را پیست کنید.
- **دفترچه‌های کنکور واقعی (۱۴۰۲–۱۴۰۵)** در ریپوهای گیت‌هاب شما هست؛ بعداً وارد `knowledge/.../raw/` می‌کنیم.

## همگام‌سازی با اپ‌های متصل (Linear / Supabase / Calendar / Vercel)
- دستور `sync` (یا toolِ MCP به همین نام) payload آمادهٔ push را در `state/sync/` می‌سازد:
  `linear.json` (پروژهٔ «کنکور ۱۴۰۶» + milestoneهای فاز + issueها)، `supabase_schema.sql` + `supabase_upserts.json` (mirror کامل state در Postgres)،
  `calendar.json` (بلوک‌های برنامهٔ امروز به‌عنوان event)، `vercel.json` (deploy داشبورد HTML).
- بعد از push با کانکتور مربوطه، idهای ریموت را با `remote <target> <json>` در `state/sync/remote.jsonl` ثبت می‌کنیم.
- هیچ credentialای در کد یا state ذخیره نمی‌شود؛ push فقط از طریق کانکتورهای متصل انجام می‌شود.
- Vercel: پروژهٔ `konkur-tutor-dashboard` (prj_kxQaeSsFhtDSTD5m1EQUppRK76qF) با rootDirectory برابر `konkur-tutor/site` ساخته شده است.
  دپلوی دستی: در Vercel UI روی پروژه ← Deploy from Git ← repo `danmillman008-hub/game` ← branch `arena/6ffcae2c-game`
  (یا با CLI: `vercel deploy --prod` روی همین repo و branch). اسنپ‌شات فعلی داشبورد در `konkur-tutor/site/index.html`
  است و با `TutorService('.').render_dashboard()` بازسازی می‌شود. نکته: کانکتور `create_deployment` چون
  projectSettings را در payload ارسال نمی‌کند با 400 پاسخ می‌دهد؛ به همین دلیل دپلوی دستی در UI یا CLI انجام می‌شود.

## ساختار
```
konkur-tutor/
  config.json                  پروفایل، وزن دروس، پارامترهای BKT/SRS/flow، فازها
  knowledge/konkur-tajrobi/    گراف دانش (topics.json) + content/ + raw/
  tutor/                       موتور engine + mcp_server.py + cli.py + integrations/ + prompts/
  skills/konkur-tutor/         SKILL.md — چطور دادهٔ یادگیری را بخوانی
  state/                       وضعیت runtime (git-ignored؛ با export_state اسنپ‌شات بگیر)
  tests/                       تست‌های unittest
  docs/                        RESEARCH-ANALYSIS.md + ARCHITECTURE.md
```

جزئیات: `docs/ARCHITECTURE.md` — تحلیل منابع: `docs/RESEARCH-ANALYSIS.md`
