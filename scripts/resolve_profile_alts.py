#!/usr/bin/env python3
"""Resolve profile include-controls via stable catalog alt-identifier UUIDs.

OSCAL profile with-ids match control.id only. Human ids rename/split across
catalog builds; props[name=alt-identifier] stay with the requirement.

Commands:
  export  Build selected-controls.json from current profile with-ids + catalog
  apply   Write profile with-ids from selected-controls.json (refresh advisory id/label/title)
  check   Exit 1 if profile with-ids != resolve(selected-controls) against catalog

Usage:
  python3 scripts/resolve_profile_alts.py export --profile gs-plusplus-rhel-host
  python3 scripts/resolve_profile_alts.py apply  --profile gs-plusplus-rhel-host
  python3 scripts/resolve_profile_alts.py check  --profile gs-plusplus-rhel-host
  python3 scripts/resolve_profile_alts.py check --all
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CATALOG = "catalogs/grundschutz-plus-plus/catalog.json"
SELECTED_NAME = "selected-controls.json"


def sort_control_id(cid: str) -> tuple:
    parts = []
    for p in cid.split("."):
        parts.append((0, int(p)) if p.isdigit() else (1, p))
    return tuple(parts)


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(data, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )


def _prop(obj: dict, name: str) -> str | None:
    for prop in obj.get("props") or []:
        if prop.get("name") == name and prop.get("value"):
            return prop.get("value")
    return None


def index_catalog(catalog_path: Path) -> tuple[dict[str, dict], dict[str, dict]]:
    """Return (by_id, by_alt) maps: {key: {id, label, title, alt}}."""
    raw = load_json(catalog_path)
    cat = raw.get("catalog", raw)
    by_id: dict[str, dict] = {}
    by_alt: dict[str, dict] = {}

    def add(ctrl: dict) -> None:
        cid = ctrl.get("id")
        if not cid:
            return
        alt = _prop(ctrl, "alt-identifier")
        row = {
            "id": cid,
            "label": _prop(ctrl, "label") or "",
            "title": ctrl.get("title") or "",
            "alt": alt,
        }
        by_id[cid] = row
        if alt:
            if alt in by_alt and by_alt[alt]["id"] != cid:
                raise SystemExit(
                    f"catalog duplicate alt-identifier {alt}: "
                    f"{by_alt[alt]['id']} and {cid}"
                )
            by_alt[alt] = row
        for ch in ctrl.get("controls") or []:
            add(ch)

    def walk(groups: list | None) -> None:
        for g in groups or []:
            for ctrl in g.get("controls") or []:
                add(ctrl)
            walk(g.get("groups"))

    walk(cat.get("groups"))
    return by_id, by_alt


def _control_entry(row: dict, alt: str) -> dict:
    return {
        "alt-identifier": alt,
        "id": row["id"],
        "label": row.get("label") or "",
        "title": row["title"],
    }


def profile_paths(name: str) -> tuple[Path, Path, Path]:
    profile_dir = REPO_ROOT / "profiles" / name
    return (
        profile_dir / "profile.json",
        profile_dir / SELECTED_NAME,
        REPO_ROOT / DEFAULT_CATALOG,
    )


def list_profiles() -> list[str]:
    root = REPO_ROOT / "profiles"
    names = []
    for p in sorted(root.iterdir()):
        if p.is_dir() and (p / "profile.json").is_file():
            names.append(p.name)
    return names


def get_with_ids(profile_path: Path) -> list[str]:
    data = load_json(profile_path)
    imports = data["profile"]["imports"]
    if not imports:
        raise SystemExit(f"{profile_path}: no imports")
    includes = imports[0].get("include-controls") or []
    if not includes:
        raise SystemExit(f"{profile_path}: no include-controls")
    return list(includes[0].get("with-ids") or [])


def set_with_ids(profile_path: Path, ids: list[str]) -> None:
    data = load_json(profile_path)
    data["profile"]["imports"][0]["include-controls"][0]["with-ids"] = ids
    write_json(profile_path, data)


def cmd_export(name: str) -> int:
    profile_path, selected_path, catalog_path = profile_paths(name)
    if not profile_path.is_file():
        raise SystemExit(f"missing profile: {profile_path}")
    by_id, _ = index_catalog(catalog_path)
    with_ids = get_with_ids(profile_path)
    controls = []
    errors = []
    for cid in with_ids:
        row = by_id.get(cid)
        if not row:
            errors.append(f"with-id not in catalog: {cid}")
            continue
        if not row["alt"]:
            errors.append(
                f"with-id {cid} has no alt-identifier "
                f"(orphan/duplicate — refuse export)"
            )
            continue
        controls.append(_control_entry(row, row["alt"]))
    if errors:
        print("export failed:", file=sys.stderr)
        for e in errors:
            print(f"  {e}", file=sys.stderr)
        return 1
    # Keep profile with-ids order (stable; do not re-sort).
    payload = {
        "description": (
            "Source of truth for profile control selection. "
            "alt-identifier is stable across catalog renames; id/label/title "
            "are advisory and refreshed by apply against the pinned catalog."
        ),
        "catalog_path": DEFAULT_CATALOG,
        "profile_path": f"profiles/{name}/profile.json",
        "controls": controls,
    }
    write_json(selected_path, payload)
    print(f"wrote {selected_path.relative_to(REPO_ROOT)} ({len(controls)} controls)")
    return 0


def resolve_selected(selected_path: Path) -> tuple[list[dict], list[str]]:
    selected = load_json(selected_path)
    catalog_rel = selected.get("catalog_path") or DEFAULT_CATALOG
    cat_path = REPO_ROOT / catalog_rel
    if not cat_path.is_file():
        return [], [f"catalog not found: {catalog_rel}"]
    _, by_alt = index_catalog(cat_path)
    controls_in = selected.get("controls") or []
    resolved = []
    errors = []
    seen_alts: set[str] = set()
    for entry in controls_in:
        alt = entry.get("alt-identifier")
        if not alt:
            errors.append(f"control entry missing alt-identifier: {entry}")
            continue
        if alt in seen_alts:
            errors.append(f"duplicate alt-identifier in selected-controls: {alt}")
            continue
        seen_alts.add(alt)
        row = by_alt.get(alt)
        if not row:
            errors.append(f"alt-identifier not in catalog: {alt}")
            continue
        resolved.append(_control_entry(row, alt))
    # Keep selected-controls.json entry order (stable; do not re-sort).
    return resolved, errors


def cmd_apply(name: str) -> int:
    profile_path, selected_path, _catalog_path = profile_paths(name)
    if not selected_path.is_file():
        raise SystemExit(f"missing {selected_path} — run export first")
    resolved, errors = resolve_selected(selected_path)
    if errors:
        print("apply failed:", file=sys.stderr)
        for e in errors:
            print(f"  {e}", file=sys.stderr)
        return 1
    new_ids = [c["id"] for c in resolved]
    current = get_with_ids(profile_path)
    if set(current) != set(new_ids):
        # Selection changed: write in selected-controls file order.
        set_with_ids(profile_path, new_ids)
        ids_note = f"rewrote {len(new_ids)} with-ids (set changed)"
    elif current != new_ids:
        # Same set, different order: keep existing with-ids order (stable).
        ids_note = f"kept {len(current)} with-ids order (set unchanged)"
    else:
        ids_note = f"with-ids unchanged ({len(current)})"
    # Refresh advisory fields in place; keep selected-controls entry order.
    selected = load_json(selected_path)
    selected["description"] = (
        "Source of truth for profile control selection. "
        "alt-identifier is stable across catalog renames; id/label/title "
        "are advisory and refreshed by apply against the pinned catalog."
    )
    by_alt = {c["alt-identifier"]: c for c in resolved}
    for entry in selected.get("controls") or []:
        got = by_alt.get(entry.get("alt-identifier"))
        if not got:
            continue
        entry["id"] = got["id"]
        entry["label"] = got["label"]
        entry["title"] = got["title"]
    write_json(selected_path, selected)
    print(f"applied -> {profile_path.relative_to(REPO_ROOT)}: {ids_note}")
    return 0


def cmd_check(name: str) -> int:
    profile_path, selected_path, _catalog_path = profile_paths(name)
    if not selected_path.is_file():
        print(f"FAIL {name}: missing {selected_path.relative_to(REPO_ROOT)}", file=sys.stderr)
        return 1
    if not profile_path.is_file():
        print(f"FAIL {name}: missing profile.json", file=sys.stderr)
        return 1
    resolved, errors = resolve_selected(selected_path)
    if errors:
        print(f"FAIL {name}: selected-controls resolve errors:", file=sys.stderr)
        for e in errors:
            print(f"  {e}", file=sys.stderr)
        return 1
    expected = {c["id"] for c in resolved}
    actual = set(get_with_ids(profile_path))
    missing = sorted(expected - actual, key=sort_control_id)
    extra = sorted(actual - expected, key=sort_control_id)
    if missing or extra:
        print(f"FAIL {name}: profile with-ids drift vs selected-controls", file=sys.stderr)
        if missing:
            print("  in selected-controls but not profile:", file=sys.stderr)
            for cid in missing:
                print(f"    {cid}", file=sys.stderr)
        if extra:
            print("  in profile but not selected-controls:", file=sys.stderr)
            for cid in extra:
                print(f"    {cid}", file=sys.stderr)
        print(
            "  fix: python3 scripts/resolve_profile_alts.py apply "
            f"--profile {name}",
            file=sys.stderr,
        )
        return 1
    # advisory id/label/title must match catalog (fatal)
    selected = load_json(selected_path)
    stale = []
    by_alt = {c["alt-identifier"]: c for c in resolved}
    for entry in selected.get("controls") or []:
        alt = entry.get("alt-identifier")
        got = by_alt.get(alt)
        if not got:
            continue
        if (
            entry.get("id") != got["id"]
            or entry.get("label") != got["label"]
            or entry.get("title") != got["title"]
        ):
            stale.append(
                f"{alt}: selected id/label/title "
                f"'{entry.get('id')}'/'{entry.get('label')}'/'{entry.get('title')}' "
                f"!= catalog '{got['id']}'/'{got['label']}'/'{got['title']}'"
            )
    if stale:
        print(
            f"FAIL {name}: selected-controls advisory id/label/title stale "
            f"(run apply):",
            file=sys.stderr,
        )
        for s in stale:
            print(f"  {s}", file=sys.stderr)
        return 1
    print(f"OK {name}: {len(expected)} controls match alt-identifier selection")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "command",
        choices=("export", "apply", "check"),
        help="export | apply | check",
    )
    parser.add_argument(
        "--profile",
        help="profile directory name under profiles/",
    )
    parser.add_argument(
        "--all",
        action="store_true",
        help="run check for every profiles/*/profile.json",
    )
    args = parser.parse_args()

    if args.command == "check" and args.all:
        names = list_profiles()
        if not names:
            print("no profiles found", file=sys.stderr)
            return 1
        rc = 0
        for name in names:
            # skip profiles without selected-controls unless we want fail —
            # require file for real profiles
            selected = REPO_ROOT / "profiles" / name / SELECTED_NAME
            if not selected.is_file():
                print(
                    f"FAIL {name}: missing {SELECTED_NAME}",
                    file=sys.stderr,
                )
                rc = 1
                continue
            rc = cmd_check(name) or rc
        return rc

    if not args.profile:
        parser.error("--profile NAME required (or --all with check)")

    if args.command == "export":
        return cmd_export(args.profile)
    if args.command == "apply":
        return cmd_apply(args.profile)
    return cmd_check(args.profile)


if __name__ == "__main__":
    sys.exit(main())
