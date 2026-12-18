"""Repeatable local installer. Never edits MCP clients or accesses Drive."""

import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import venv

if sys.version_info < (3, 11):
    raise SystemExit("Python 3.11+ required")

ROOT = Path(__file__).resolve().parent
UV_VERSION = "0.14.0"
parser = argparse.ArgumentParser()
parser.add_argument("--demo", action="store_true")
parser.add_argument("--web", action="store_true")
parser.add_argument("--test", action="store_true", help="also install the locked test extra")
args = parser.parse_args()

# The public source archive deliberately has no private bank. Fail before
# creating environments or contacting a package index in that configuration.
if not args.demo:
    required = [
        ROOT / "examples/biology.json",
        ROOT / "examples/chemistry.json",
        ROOT / "examples/books.json.gz",
    ]
    missing = [str(path.relative_to(ROOT)) for path in required if not path.is_file()]
    if missing:
        raise SystemExit(
            "BLOCKED: بانک خصوصی در این source archive نیست: "
            + ", ".join(missing)
            + ". برای نمونهٔ ساختگی از --demo استفاده کن؛ جایگزین دانلود نمی‌شود."
        )


def pinned_uv():
    """Bootstrap one pinned uv inside the project, independent of global tools."""
    tool = ROOT / ".uv-tool"
    binary = tool / ("Scripts" if os.name == "nt" else "bin")
    executable = binary / ("uv.exe" if os.name == "nt" else "uv")
    if executable.is_file():
        return executable
    python = binary / ("python.exe" if os.name == "nt" else "python")
    if not python.is_file():
        venv.create(tool, with_pip=True)
    subprocess.run(
        [
            str(python),
            "-m",
            "pip",
            "install",
            "--disable-pip-version-check",
            f"uv=={UV_VERSION}",
        ],
        check=True,
        cwd=ROOT,
    )
    return executable


uv = pinned_uv()
sync = [str(uv), "sync", "--locked"]
if args.test:
    sync += ["--extra", "test"]
subprocess.run(sync, check=True, cwd=ROOT)

environment = ROOT / ".venv"
binary = environment / ("Scripts" if os.name == "nt" else "bin")
python = binary / ("python.exe" if os.name == "nt" else "python")
folder = ROOT / ("demo-data" if args.demo else "my-data")
(folder / "inbox").mkdir(parents=True, exist_ok=True)
env = dict(os.environ, KONKOOR_HOME=str(folder))
if args.demo:
    env["KONKOOR_PREVIEW"] = "1"
else:
    env.pop("KONKOOR_PREVIEW", None)
cmd = [str(python), "-m", "konkoor.cli"]
subprocess.run(
    cmd + (["demo"] if args.demo else ["import", str(ROOT / "examples/biology.json")]),
    env=env,
    check=True,
    cwd=folder,
)
if not args.demo:
    for filename, action in (
        ("chemistry.json", "import"),
        ("books.json.gz", "install-texts"),
    ):
        subprocess.run(
            cmd + [action, str(ROOT / "examples" / filename)],
            env=env,
            check=True,
            cwd=folder,
        )

config_env = {"KONKOOR_HOME": str(folder)}
if args.demo:
    config_env["KONKOOR_PREVIEW"] = "1"
config = {
    "mcpServers": {
        "konkoor": {
            "command": cmd[0],
            "args": [*cmd[1:], "serve"],
            "env": config_env,
        }
    }
}
target = ROOT / ("mcp.demo.json" if args.demo else "mcp.local.json")
target.write_text(json.dumps(config, ensure_ascii=False, indent=2), encoding="utf8")
print(target, flush=True)
if args.web:
    # Default remains loopback-only. Arena can explicitly run the module with
    # KONKOOR_PREVIEW=1 and host=0.0.0.0 for its proxied live preview.
    subprocess.run(cmd + ["web"], check=True, cwd=folder, env=env)
