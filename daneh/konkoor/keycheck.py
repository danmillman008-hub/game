"""Conservative cross-check for numbered Persian solution headings. No inferred keys."""

import re
from collections import defaultdict
from .store import norm

# Ignore unlabeled pairs such as a page range or algebraic expression.
_HEAD = re.compile(
    r"(?<![\w.])([1-9]\d{0,4})\s*[-−_–—:.)،]?\s*گزینه(?:\s*[یٔ])?\s*[(\[«]?\s*([1-4])(?!\d)"
)
_REVERSE = re.compile(
    r"گزینه(?:\s*[یٔ])?\s*[(\[«]?\s*([1-4])\s*[)\]»]?\s*[-−_–—:]\s*([1-9]\d{0,4})(?!\d)"
)


def headings(text):
    answers = defaultdict(set)
    for line in text.splitlines():
        line = norm(line.replace("ـ", "-")).replace("گزینهی", "گزینه")
        for num, choice in _HEAD.findall(line):
            answers[int(num)].add(int(choice))
        for choice, num in _REVERSE.findall(line):
            answers[int(num)].add(int(choice))
    return answers


def number(q):
    # Explicit publisher number first. Never use an internal id or page number.
    refs = set()
    for s in (q.source, q.key_source, q.stem):
        for n in re.findall(
            r"(?:تست|سوال|پرسش)\s*(?:شماره[ٔی]?\s*)?([1-9]\d{0,4})(?!\d)", norm(s)
        ):
            refs.add(int(n))
    first = re.match(r"^([1-9]\d{0,4})\s*[-–—.)]", norm(q.stem))
    if first:
        refs.add(int(first[1]))
    return refs


def audit(q, raw):
    refs = number(q)
    if len(refs) > 1:
        return "conflict"
    if not refs:
        return "unknown"
    candidates = headings(raw).get(next(iter(refs)))
    if not candidates:
        return "unknown"
    return "match" if candidates == {q.answer} else "conflict"
