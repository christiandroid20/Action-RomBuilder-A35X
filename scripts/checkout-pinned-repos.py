#!/usr/bin/env python3
"""Check out the exact device and vendor tree commits pinned in ROM Builder config."""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path


def fail(message: str) -> None:
    print(f"ERROR: {message}", file=sys.stderr)
    raise SystemExit(2)


def run(command: list[str], cwd: Path | None = None) -> str:
    result = subprocess.run(command, cwd=cwd, check=False, capture_output=True, text=True)
    if result.returncode != 0:
        fail(
            f"Command failed ({result.returncode}): {' '.join(command)}\n"
            f"{result.stderr[-3000:]}"
        )
    return result.stdout.strip()


def checkout(config: dict, key: str, destination: Path) -> None:
    item = config[key]
    url = item["repository"].rstrip("/")
    revision = item["revision"]
    shutil.rmtree(destination, ignore_errors=True)
    destination.mkdir(parents=True, exist_ok=True)
    run(["git", "init", str(destination)])
    run(["git", "remote", "add", "origin", url + ".git"], cwd=destination)
    run(["git", "fetch", "--depth=1", "origin", revision], cwd=destination)
    run(["git", "checkout", "--detach", "FETCH_HEAD"], cwd=destination)
    actual = run(["git", "rev-parse", "HEAD"], cwd=destination)
    if actual.lower() != revision.lower():
        fail(f"{key} checkout mismatch: expected {revision}, received {actual}")
    print(f"{key}: {url}@{actual}")


def main() -> None:
    if len(sys.argv) != 3:
        fail("Usage: checkout-pinned-repos.py DEVICE_TREE_DIR VENDOR_TREE_DIR")
    root = Path(__file__).resolve().parents[1]
    config = json.loads((root / "config/rom-builder.defaults.json").read_text(encoding="utf-8"))
    checkout(config, "device_tree", Path(sys.argv[1]).resolve())
    checkout(config, "vendor_tree", Path(sys.argv[2]).resolve())


if __name__ == "__main__":
    main()
