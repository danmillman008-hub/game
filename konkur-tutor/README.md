# konkur-tutor — اکوسیستم یادگیری تطبیقی برای کنکور

یک «harness یادگیری» agent-native برای کنکور سراسری، ساخته‌شده با آنالیز
ریپوهای متن‌باز (DeepTutor، LearnHarness، OpenHarness، tutor-mcp، learn-shell، Gramophone)
وهای آزمایشگاهی — خلاصهٔ کامل در `docs/RESEARCH-ANALYSIS.md`.

## شروع سریع
```bash
cd konkur-tutor
python3 -m unittest discover -s tests        # تست‌ها (۴۰ تست)
python3 -m tutor.cli --root .                  # واسط خط فرمان (help) — دستور dashboard هم dashبورد HTML می‌سازد
python3 -m tutor.mcp_server --root .           # سرور MCP (۲۳ tool، برای اتصال به هر MCP client)
```
بانک سؤال با ۱۶ سؤال seed (`knowledge/konkur-tajrobi/questions/seed.jsonl`) شروع می‌شود
و با arrival منابع واقعی (Monta paste / دفترچه‌های کنکور) پر می‌شود.
Python 3.10+، فقط کتابخانهٔ استاندارد — نیازی به نصب هیچ پکیجی نیست.

## استفاده با من در این چت
1. هر جلسه بگو «بریم»؛ من `get_learner_brief` را می‌گیرم و برنامهٔ امروز را نشان می‌دهم.
2. ترتیب جلسه: مرور → تدریس → تمرین → (در فاز ۳) آزمون جامع.
3. هر جواب با `record_answer` ثبت می‌شود (BKT + SRS + flow به‌روز می‌شوند).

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
