#!/usr/bin/env python3
"""Materialize human-readable profile markdown; keep UUID paths as symlinks.

Trestle ``profile-generate`` names paths from OSCAL ``id`` (BSI Zielbild:
``_<uuid>``). Humans browse catalog prop ``label`` (e.g. ``KONF.5.1``).

GitHub does not render symlink targets as file content — it only shows the
link text. So the **label tree holds the real files** (browse/edit on GitHub),
and ``md_profiles/.by-id/<profile>/`` keeps the UUID layout as symlinks
(trestle generate output; CI does not assemble markdown back into JSON).

Flow (after ``profile-generate --force-overwrite`` into ``.by-id``)::

    md_profiles/<profile>/KONF.5/KONF.5.1.md   # real file (moved)
    md_profiles/.by-id/<profile>/_…/_….md      # symlink -> label path

Browse names come from the pinned catalog (groups + controls). UUID-as-id
nodes require prop ``label``; legacy human-id nodes keep the OSCAL ``id`` as
the path segment (group ``label`` is often only a numeric suffix).

Do not assemble the label tree (directory names would be treated as OSCAL ids).
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import sys
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CATALOG = "catalogs/grundschutz-plus-plus/catalog.json"
SELECTED_NAME = "selected-controls.json"
UUID_ID_RE = re.compile(
    r"^_?[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$",
    re.IGNORECASE,
)


def _prop(obj: dict, name: str) -> str | None:
    for prop in obj.get("props") or []:
        if prop.get("name") == name:
            return prop.get("value")
    return None


def _browse_name(nid: str, label: str | None) -> str:
    """Path segment for GitHub browse.

    UUID-as-id catalogs (BSI Zielbild) put the human code in ``label``
    (``KONF.5``). Legacy human-id catalogs often store only a numeric segment
    in group ``label`` (``5`` for ``KONF.5``) — keep the OSCAL ``id`` there so
    browse paths stay ``KONF.5/...``.
    """
    if UUID_ID_RE.match(nid):
        if not label:
            raise SystemExit(f"UUID control/group id {nid!r} missing prop label")
        return label
    return nid


def _index_browse_names(catalog: dict) -> dict[str, str]:
    """Map OSCAL id -> browse path segment for groups and controls."""
    names: dict[str, str] = {}

    def add(node: dict) -> None:
        nid = node.get("id")
        if not nid:
            return
        name = _browse_name(nid, _prop(node, "label"))
        if nid in names and names[nid] != name:
            raise SystemExit(
                f"duplicate id {nid!r} with conflicting browse names "
                f"{names[nid]!r} vs {name!r}"
            )
        names[nid] = name
        for child in node.get("controls") or []:
            add(child)

    def walk_groups(groups: list | None) -> None:
        for group in groups or []:
            add(group)
            walk_groups(group.get("groups"))

    walk_groups(catalog.get("groups"))
    for control in catalog.get("controls") or []:
        add(control)
    return names

def _catalog_path_for_profile(root: Path, profile: str) -> Path:
    selected = root / "profiles" / profile / SELECTED_NAME
    if selected.is_file():
        data = json.loads(selected.read_text(encoding="utf-8"))
        rel = data.get("catalog_path") or DEFAULT_CATALOG
        return (root / rel).resolve()
    return (root / DEFAULT_CATALOG).resolve()


def materialize_label_tree(
    *,
    by_id_root: Path,
    label_root: Path,
    catalog_json: Path,
) -> int:
    with catalog_json.open(encoding="utf-8") as fh:
        payload = json.load(fh)
    catalog = payload.get("catalog", payload)
    browse = _index_browse_names(catalog)

    if not by_id_root.is_dir():
        raise SystemExit(f"by-id markdown root missing: {by_id_root}")

    if label_root.exists():
        shutil.rmtree(label_root)
    label_root.mkdir(parents=True)

    md_files = sorted(
        p for p in by_id_root.rglob("*.md") if p.is_file() and not p.is_symlink()
    )

    moved = 0
    for md_path in md_files:
        control_id = md_path.stem
        control_name = browse.get(control_id)
        if control_name is None:
            raise SystemExit(f"no browse name for control id {control_id!r} ({md_path})")

        rel_parent = md_path.parent.relative_to(by_id_root)
        label_parts: list[str] = []
        for part in rel_parent.parts:
            part_name = browse.get(part)
            if part_name is None:
                raise SystemExit(
                    f"no browse name for path id {part!r} (under {md_path})"
                )
            label_parts.append(part_name)

        label_path = label_root.joinpath(*label_parts, f"{control_name}.md")
        label_path.parent.mkdir(parents=True, exist_ok=True)
        if label_path.exists() or label_path.is_symlink():
            raise SystemExit(f"duplicate label path: {label_path}")

        md_path.rename(label_path)
        target = os.path.relpath(label_path, start=md_path.parent)
        md_path.symlink_to(target)
        moved += 1

    return moved

def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--profile",
        required=True,
        help="Profile name (directory under profiles/ and md_profiles/)",
    )
    parser.add_argument(
        "--trestle-root",
        type=Path,
        default=Path.cwd(),
        help="Trestle workspace root (default: cwd)",
    )
    parser.add_argument(
        "--catalog",
        type=Path,
        help="Override catalog.json path (default: from selected-controls or pin)",
    )
    args = parser.parse_args(argv)

    root = args.trestle_root.resolve()
    profile = args.profile
    by_id_root = root / "md_profiles" / ".by-id" / profile
    label_root = root / "md_profiles" / profile
    catalog_json = (
        args.catalog.resolve()
        if args.catalog
        else _catalog_path_for_profile(root, profile)
    )

    if not catalog_json.is_file():
        raise SystemExit(f"catalog json missing: {catalog_json}")

    moved = materialize_label_tree(
        by_id_root=by_id_root,
        label_root=label_root,
        catalog_json=catalog_json,
    )
    print(
        f"Materialized {moved} controls at {label_root}; "
        f"UUID symlinks under {by_id_root}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
