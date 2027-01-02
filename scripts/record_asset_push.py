#!/usr/bin/env python3
"""Record the newest commit of hank3149/3d-asset into asset-push.json.

The grid's `github` card follows only commits of hank3149/3d-asset. That repository
is private, so the public page refresh cannot read it anonymously; the pusher runs
this once after pushing to 3d-asset, commits asset-push.json here, and the next
scheduled run of scripts/update_order.py picks it up.

Usage
-----
    python3 scripts/record_asset_push.py /path/to/3d-asset-clone

Options
-------
    --out PATH   write somewhere other than <repo root>/asset-push.json
    --check      print the record without writing
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_OUT = ROOT / "asset-push.json"
ASSET_REPO = "hank3149/3d-asset"


def latest_commit(repo_dir: str) -> dict:
    """Return the newest commit as {repo, sha, committed_at (UTC ISO), title}."""
    out = subprocess.run(
        ["git", "-C", repo_dir, "log", "-1", "--format=%H%x00%cI%x00%s"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.rstrip("\n")
    parts = out.split("\x00")
    if len(parts) != 3 or not parts[0]:
        raise SystemExit(f"could not read the newest commit of {repo_dir}")
    sha, committed_at, title = parts
    return {
        "repo": ASSET_REPO,
        "sha": sha,
        "committed_at": committed_at,
        "title": title,
    }


def write_record(record: dict, out: Path) -> None:
    out.write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("repo_dir", help="path to a clone of hank3149/3d-asset")
    parser.add_argument("--out", default=str(DEFAULT_OUT), help="output path (default: asset-push.json at the repo root)")
    parser.add_argument("--check", action="store_true", help="print the record without writing")
    args = parser.parse_args(argv)

    record = latest_commit(args.repo_dir)
    if args.check:
        print(json.dumps(record, ensure_ascii=False, indent=2))
        return 0
    out = Path(args.out)
    write_record(record, out)
    print(f"wrote {out}: {record['sha'][:7]} {record['committed_at']} {record['title']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
