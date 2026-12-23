#!/usr/bin/env python3
"""Set profile metadata.version (and last-modified) without markdown assemble."""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--profile",
        required=True,
        help="Profile directory name under profiles/",
    )
    parser.add_argument("--version", required=True, help="New metadata.version value")
    parser.add_argument("--trestle-root", type=Path, default=Path.cwd())
    args = parser.parse_args(argv)

    path = args.trestle_root / "profiles" / args.profile / "profile.json"
    if not path.is_file():
        raise SystemExit(f"profile missing: {path}")

    payload = json.loads(path.read_text(encoding="utf-8"))
    profile = payload.get("profile", payload)
    metadata = profile.setdefault("metadata", {})
    metadata["version"] = args.version
    metadata["last-modified"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    path.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    print(f"Stamped {path} version={args.version}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
