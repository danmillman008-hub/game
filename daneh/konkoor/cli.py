from pathlib import Path
import argparse, json, os, sys
from .store import publish, Pack, dump, home, db
from . import library, study


def demo():
    return publish(
        Pack.model_validate_json(
            Path(__file__).with_name("demo.json").read_text(encoding="utf8")
        )
    )


def main():
    p = argparse.ArgumentParser(prog="konkoor")
    commands = p.add_subparsers(dest="action", required=True)
    for name in ["serve", "info", "demo", "schema", "books"]:
        commands.add_parser(name)
    sub = commands.add_parser("install-texts")
    sub.add_argument("file", type=Path)
    sub = commands.add_parser("scan-folder")
    sub.add_argument("folder", type=Path)
    sub.add_argument("--ocr", action="store_true")
    sub = commands.add_parser("scan")
    sub.add_argument("file")
    sub.add_argument("--mode", choices=["auto", "ocr", "vision"], default="auto")
    sub.add_argument("--start", type=int, default=1)
    sub.add_argument("--end", type=int)
    sub.add_argument("--redo", action="store_true")
    sub = commands.add_parser("correct")
    sub.add_argument("book")
    sub.add_argument("page", type=int)
    sub.add_argument("file", type=Path)
    sub = commands.add_parser("extract")
    sub.add_argument("book")
    sub.add_argument("kind", choices=["topics", "questions", "exams"])
    sub.add_argument("start", type=int)
    sub.add_argument("end", type=int)
    sub.add_argument("output", type=Path)
    sub.add_argument("--key-page", type=int)
    sub.add_argument("--key-book")
    sub.add_argument("--refresh", action="store_true")
    sub = commands.add_parser("import")
    sub.add_argument("file", type=Path)
    sub = commands.add_parser("search")
    sub.add_argument("query")
    sub = commands.add_parser("web")
    sub.add_argument("--port", type=int, default=8765)
    sub.add_argument("--host", default="127.0.0.1")
    a = p.parse_args()
    match a.action:
        case "serve":
            from .server import app

            return app.run(transport="stdio")
        case "web":
            from .web import run

            return run(port=a.port, host=a.host)
        case "info":
            out = dict(
                home=str(home()),
                api=bool(os.getenv("KONKOOR_API_KEY") or os.getenv("OPENAI_API_KEY")),
                model=os.getenv("KONKOOR_MODEL"),
                state=study.dashboard(),
            )
        case "demo":
            with db() as c:
                if c.execute(
                    "select count(*) from topics where id not like 'demo.%'"
                ).fetchone()[0]:
                    raise ValueError("از پوشهٔ جداگانه برای دمو استفاده کن")
            out = demo()
        case "schema":
            out = Pack.model_json_schema()
        case "import":
            out = publish(
                Pack.model_validate_json(a.file.read_text(encoding="utf-8-sig"))
            )
        case "install-texts":
            out = library.install_texts(a.file)
        case "scan-folder":
            if not a.folder.is_dir():
                raise ValueError("مسیر پوشه معتبر نیست")
            out = dict(files=0, failed=0, processed=0, skipped=0)
            for path in sorted(a.folder.rglob("*")):
                if (
                    path.suffix.lower() != ".pdf"
                    or path.is_symlink()
                    or not path.is_file()
                ):
                    continue
                out["files"] += 1
                try:
                    result = library.scan(path, "ocr" if a.ocr else "auto")
                except Exception as exc:
                    result = dict(failed=1, first_error=str(exc)[:300])
                for k in ("failed", "processed", "skipped"):
                    out[k] += result.get(k, 0)
                print(dump(dict(file=str(path), **result)), flush=True)
        case "scan":
            if a.mode == "vision" and not a.end:
                raise ValueError("برای کنترل هزینه --end را تعیین کن")
            out = library.scan(a.file, a.mode, a.start, a.end, a.redo)
        case "books":
            out = library.catalog()
        case "search":
            out = library.find(a.query)
        case "correct":
            out = library.correct(
                a.book, a.page, a.file.read_text(encoding="utf-8-sig")
            )
        case "extract":
            if a.output.exists():
                raise ValueError("نام تازه انتخاب کن")
            obj, warnings = library.extract(
                a.book, a.start, a.end, a.kind, a.key_page, a.refresh, a.key_book
            )
            a.output.write_text(
                json.dumps(
                    obj, ensure_ascii=False, indent=2, default=lambda m: m.model_dump()
                ),
                encoding="utf8",
            )
            out = {"draft": str(a.output), "warnings": warnings}
    print(dump(out))
    if isinstance(out, dict) and out.get("failed"):
        sys.exit(2)


if __name__ == "__main__":
    main()
