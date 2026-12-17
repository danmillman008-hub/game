# Practice — حلقهٔ تمرین بازیابی فعال (retrieval practice)

> شواهد آزمایشگاهی (ARCHIVE_FORENSICS): حلقهٔ کامل تمرین بازیابی → gain 0.81،
> retention 0.67، transfer 0.65؛ در مقابل چت «فقط توضیح» → transfer 0.08.
> تمرین، سازوکار اصلی یادگیری است — هرگز حذفش نکن.

## روش
1. سؤال‌ها را از بانک با mix متناسب با flow بگیر (`list_questions` یا sample).
2. سؤال را **بدون راهنمایی** بده.
3. اگر کاربر سردرگم شد → **نردبان راهنمایی**: سطح ۱: اشاره به definizione..
   سطح ۲: اشاره به페이지..
   سطح ۳: شروع راه‌حل.
   هر استفاده از راهنمایی یعنی `record_answer(.., aided=true)`.
4. بعد از هر سؤال:
   - `record_answer(topic_id, correct, aided, question_id, confidence, think_aloud)`
   - اگر غلط بود: `log_mistake` + تحلیل دام (`trap_tags`)
   - پاسخ تشریحی کامل + «چرا گزینه‌های غلط دام بودند» را نشان بده.
5. تلاش غلط هم ثبت می‌شود (رفتار Mimo: tries >= 1).

## انتخاب سؤال
- از frontier گراف بگیر (`get_next_topic`)، نه purely تصادفی.
- حدود ۳ دقیقه به ازای هر سؤال.
