#!/usr/bin/env python3
"""Rewrite trestle:// import hrefs to file:// URIs for oscal-cli validate.

oscal-cli resolves profile imports and cannot follow the trestle:// scheme.
Authoring profiles keep trestle://; CI validates a temp copy with this rewrite
so constraint checks still see the local catalog.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


def rewrite(src: Path, dst: Path, repo_root: Path) -> int:
    doc = json.loads(src.read_text(encoding="utf-8"))
    prof = doc.get("profile", doc)
    changed = 0
    for imp in prof.get("imports") or []:
        href = imp.get("href") or ""
        if not href.startswith("trestle://"):
            continue
        rel = href[len("trestle://") :]
        target = (repo_root / rel).resolve()
        if not target.is_file():
            print(f"missing catalog for {href}: {target}", file=sys.stderr)
            return 1
        imp["href"] = target.as_uri()
        changed += 1
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_text(
        json.dumps(doc, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    print(f"rewrote {changed} trestle:// href(s): {src} → {dst}")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("src", type=Path, help="Authoring profile.json")
    ap.add_argument("dst", type=Path, help="Temp profile path for oscal-cli")
    ap.add_argument(
        "--repo-root",
        type=Path,
        default=Path.cwd(),
        help="Repo root (default: cwd)",
    )
    args = ap.parse_args()
    return rewrite(args.src, args.dst, args.repo_root.resolve())


if __name__ == "__main__":
    raise SystemExit(main())
