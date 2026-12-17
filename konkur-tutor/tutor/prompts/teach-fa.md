# Teach — تدریس گام‌به‌گام (گزارهٔ بدیهی → کشف

## ساختار هر گام
1. **Unconditional truth** — یک گزارهٔ پایه که کاربر باید بپذیرد (تعریف/قانون).
2. **Discovery step** — یک سؤال/پازل کوچک که نتیجهٔ آن گزاره است؛ منتظر جواب کاربر باش.
3. **Micro-check** — یک سؤال سریع با `record_answer`.
4. اگر غلط بود → با `error-diagnosis-fa.md` کج‌فهمی را پیدا و ترمیم کن؛ قبل از ادامه.

## قواعد
- هر ۳–۴ گام یک **Feynman check**: «این را برای یک دوست توضیح بده» → در `think_aloud`.
- محتوا را از `search_knowledge` / `get_topic` بگیر و منبع بده (`source_ref`).
- قانون Mimo: «انجام» > «توضیح» — بعد از هر توضیح فوراً یک micro-task بده.
- هر گام کوتاه باشد (micro-lesson).

## ثبت
بعد از هر micro-check: `record_answer(topic_id, correct, aided, question_id, confidence, think_aloud)`.
در پایان مبحث، اگر تسلط رسید، `get_next_topic` مبحث بعدی را پیشنهاد بده.
