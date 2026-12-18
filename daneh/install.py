"""Installer for a private local copy. Does not edit the user's MCP clients."""

import argparse, json, os, subprocess, sys, venv
from pathlib import Path

if sys.version_info < (3, 11):
    raise SystemExit("Python 3.11+ required")
root = Path(__file__).resolve().parent
parser = argparse.ArgumentParser()
parser.add_argument("--demo", action="store_true")
parser.add_argument("--web", action="store_true")
args = parser.parse_args()
env = root / ".venv"
bin = env / ("Scripts" if os.name == "nt" else "bin")
python = bin / ("python.exe" if os.name == "nt" else "python")
if not python.exists():
    venv.create(env, with_pip=True)
subprocess.run([str(python), "-m", "pip", "install", str(root)], check=True)
folder = root / ("demo-data" if args.demo else "my-data")
os.environ["KONKOOR_HOME"] = str(folder)
(folder / "inbox").mkdir(parents=True, exist_ok=True)
cmd = [str(python), "-m", "konkoor.cli"]
subprocess.run(
    cmd + (["demo"] if args.demo else ["import", str(root / "examples/biology.json")]),
    env=os.environ,
    check=True,
    cwd=folder,
)
if not args.demo:
    subprocess.run(
        cmd + ["import", str(root / "examples/chemistry.json")],
        env=os.environ,
        check=True,
        cwd=folder,
    )
    subprocess.run(
        cmd + ["install-texts", str(root / "examples/books.json.gz")],
        env=os.environ,
        check=True,
        cwd=folder,
    )
config = {
    "mcpServers": {
        "konkoor": {
            "command": cmd[0],
            "args": [*cmd[1:], "serve"],
            "env": {"KONKOOR_HOME": str(folder)},
        }
    }
}
target = root / ("mcp.demo.json" if args.demo else "mcp.local.json")
target.write_text(json.dumps(config, ensure_ascii=False, indent=2), encoding="utf8")
print(target, flush=True)
if args.web:
    subprocess.run(cmd + ["web"], check=True, cwd=folder)
