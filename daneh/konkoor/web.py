"""Optional single-learner UI. Provider access is opt-in, post-score and local only."""

from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
import json, os
from . import study, pathway, cycles
from .maze import calendar
from . import library
from .store import dump

ASSETS = Path(__file__).parent


def coach_status():
    preview = os.getenv("KONKOOR_PREVIEW") == "1"
    opted_in = not preview and os.getenv("KONKOOR_COACH") == "1"
    configured = bool(
        (os.getenv("KONKOOR_API_KEY") or os.getenv("OPENAI_API_KEY"))
        and os.getenv("KONKOOR_MODEL")
    )
    available = opted_in and configured
    if preview:
        reason = "مربی بیرونی در پیش‌نمایش غیرفعال است؛ راهنمای محلی فعال است"
    elif not opted_in:
        reason = "ارسال به API خاموش است؛ راهنمای محلی فعال است"
    elif not configured:
        reason = "کلید یا مدل تنظیم نشده؛ بدون درخواست شبکه، راهنمای محلی"
    else:
        reason = "ارسال فقط پس از نمره‌دهی و تأیید صریح کاربر"
    return dict(
        opted_in=opted_in,
        configured=configured,
        available=available,
        vision=available and os.getenv("KONKOOR_COACH_VISION") == "1",
        reason=reason,
    )


def coach_enabled():
    return coach_status()["available"]


def feedback(sid, qid):
    if not coach_status()["opted_in"]:
        raise ValueError("ارسال داده به مربی غیرفعال است")
    # With opt-in but no key/model, mentor.advise returns local guidance without
    # any network request. Availability is reported separately in state().
    return study.coach(sid, qid)


def state():
    hist = study.history(1)
    coach = coach_status()
    return dict(
        profile=study.dashboard(),
        coach=coach["available"],
        coach_opted_in=coach["opted_in"],
        coach_status=coach,
        vision=coach["vision"],
        coverage=study.coverage(),
        cycle=cycles.latest(),
        mistakes=[] if hist and not hist[0]["closed"] else pathway.mistakes(),
        plan=study.plan(),
        calendar=calendar(),
        active=hist[0]["id"] if hist and not hist[0]["closed"] else None,
        demo=os.getenv("KONKOOR_PREVIEW") == "1",
    )


OPS = dict(
    state=state,
    feedback=feedback,
    books=library.catalog,
    search=library.find,
    page=library.page_text,
    guided=pathway.guided,
    suggest=pathway.suggest,
    timed=pathway.timed,
    plan=study.plan,
    lesson=study.lesson,
    start=study.start,
    answer=study.answer,
    close=study.close,
    hint=study.hint,
    resume=study.resume,
    coverage=study.coverage,
    cycle_start=cycles.start,
    cycle_status=lambda cycle: cycles.status(cycle),
    cycle_advance=lambda cycle, action, expected=None: cycles.advance(
        cycle, action, expected
    ),
)


class Handler(BaseHTTPRequestHandler):
    def send(self, data, mime="application/json", status=200):
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; style-src 'self' 'unsafe-inline'; script-src 'self' 'unsafe-inline'; base-uri 'none'; form-action 'none'",
        )
        if mime == "application/zip":
            self.send_header(
                "Content-Disposition", 'attachment; filename="konkoor-mcp.zip"'
            )
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        path = self.path.split("?")[0]
        if path == "/icon.svg":
            return self.send(
                b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 48 48"><rect width="48" height="48" rx="15" fill="#6545ce"/><path d="M23 34Q9 32 10 19Q23 19 23 34" fill="#fff"/><path d="M25 28Q24 11 39 10Q40 25 25 28" fill="#a9f1da"/></svg>',
                "image/svg+xml",
            )
        if path == "/":
            return self.send(
                (ASSETS / "index.html").read_bytes(), "text/html; charset=utf-8"
            )
        if path.startswith("/question/"):
            from urllib.parse import unquote

            try:
                _, _, sid, qid = path.split("/")
                return self.send(
                    pathway.image_path(sid, unquote(qid)).read_bytes(), "image/webp"
                )
            except (OSError, ValueError):
                return self.send_error(404)
        if path == "/vazir.woff2":
            return self.send((ASSETS / "vazir.woff2").read_bytes(), "font/woff2")
        if path == "/package" and os.getenv("KONKOOR_PREVIEW") == "1":
            return self.send(
                (ASSETS.parent / "konkoor-mcp.zip").read_bytes(), "application/zip"
            )
        self.send_error(404)

    def do_POST(self):
        if (
            self.path != "/action"
            or self.headers.get("X-Konkoor") != "1"
            or self.headers.get("Sec-Fetch-Site") == "cross-site"
        ):
            return self.send_error(403)
        try:
            n = int(self.headers["Content-Length"])
            if not 0 < n < 16000:
                raise ValueError("درخواست نامعتبر")
            req = json.loads(self.rfile.read(n))
            self.send(dump(OPS[req["action"]](**req["args"])).encode())
        except (ValueError, KeyError, TypeError, AttributeError) as e:
            self.send(dump(dict(error=str(e))).encode(), status=400)


def run(port=8765, host="127.0.0.1"):
    if host not in ("127.0.0.1", "localhost", "::1") and os.getenv(
        "KONKOOR_PREVIEW"
    ) != "1":
        raise ValueError("اتصال غیرlocal فقط با KONKOOR_PREVIEW=1 مجاز است")
    print(f"http://{host}:{port}", flush=True)
    HTTPServer((host, port), Handler).serve_forever()
