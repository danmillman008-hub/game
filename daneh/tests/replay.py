""" Reproducible synthetic policy evaluation. No learning effect is assumed."""

import argparse
import json
from pathlib import Path

from konkoor.evaluation import evaluate


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--learners", type=int, default=60)
    parser.add_argument("--items", type=int, default=24)
    parser.add_argument("--seed", type=int, default=1405)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    report = evaluate(args.learners, args.items, args.seed)
    text = json.dumps(report, ensure_ascii=False, indent=2) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(text, encoding="utf-8")
    print(text, end="")


if __name__ == "__main__":
    main()
