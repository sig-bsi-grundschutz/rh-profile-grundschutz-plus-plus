#!/usr/bin/env python3
"""Export trestle profile.json into BSI Stand-der-Technik profile shape.

Authoring stays trestle (profiles/<name>/profile.json + selected-controls.json).
This script does **not** rewrite the authoring file. It writes a submission-
oriented OSCAL profile under exports/sdt/ that follows
Stand-der-Technik-Bibliothek documentation/datamodel/Anleitung-OSCAL-Profile.md
and OSCAL-Felder-BSI.md (#uuid import + back-matter, oscal-version 1.2.3,
fresh last-modified …SSZ).

Identity, creator, and BSI props come from profile.json metadata.
Export-only knobs (catalog_resource_uuid, export_filename) live in
profiles/<name>/sdt-export.json — those cannot sit in authoring while
imports.href stays trestle://….

Usage:
  python3 scripts/export_sdt_profile.py --profile gs-plusplus-rhel-host
  python3 scripts/export_sdt_profile.py --profile gs-plusplus-rhel-host --check
  python3 scripts/export_sdt_profile.py --profile gs-plusplus-rhel-host -o /tmp/out.json
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlparse
from urllib.request import urlopen

REPO_ROOT = Path(__file__).resolve().parents[1]
BSI_NS = (
    "https://github.com/BSI-Bund/Stand-der-Technik-Bibliothek/"
    "tree/main/documentation/namespaces"
)
OSCAL_VERSION = "1.2.3"
DOC_SCHEME = "https://www.ietf.org/rfc/rfc9562"
LAST_MOD_RE = re.compile(r"^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z$")


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(data, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )


def utc_now_whole_seconds() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).strftime(
        "%Y-%m-%dT%H:%M:%SZ"
    )


def bsi_prop(name: str, value: str) -> dict[str, str]:
    return {"name": name, "ns": BSI_NS, "value": value}


def profile_paths(name: str) -> tuple[Path, Path, Path]:
    base = REPO_ROOT / "profiles" / name
    return (
        base / "profile.json",
        base / "sdt-export.json",
        REPO_ROOT / "catalogs" / "grundschutz-plus-plus" / "catalog.json",
    )


def resolve_catalog_path(cfg: dict, profile_dir: Path) -> Path:
    rel = cfg.get("catalog_path")
    if rel:
        return (REPO_ROOT / rel).resolve()
    selected = profile_dir / "selected-controls.json"
    if selected.exists():
        data = load_json(selected)
        if data.get("catalog_path"):
            return (REPO_ROOT / data["catalog_path"]).resolve()
    return (REPO_ROOT / "catalogs" / "grundschutz-plus-plus" / "catalog.json").resolve()


_GITHUB_BLOB_RE = re.compile(
    r"^https://github\.com/(?P<owner>[^/]+)/(?P<repo>[^/]+)/blob/"
    r"(?P<ref>[^/]+)/(?P<path>.+)$"
)


def github_blob_to_raw(href: str) -> str:
    """Turn github.com/.../blob/<ref>/... into raw.githubusercontent.com (catalog JSON)."""
    m = _GITHUB_BLOB_RE.match(href)
    if not m:
        return href
    return (
        f"https://raw.githubusercontent.com/{m['owner']}/{m['repo']}/"
        f"{m['ref']}/{m['path']}"
    )


def pick_catalog_rlink(
    src_meta: dict, catalog: dict, catalog_path: Path
) -> dict[str, Any]:
    """Prefer existing metadata.links reference to BSI resolved catalog."""
    href = None
    for link in src_meta.get("links") or []:
        if link.get("rel") == "reference" and link.get("href"):
            href = link["href"]
            break
    if not href:
        href = str(catalog_path.relative_to(REPO_ROOT))
    else:
        href = github_blob_to_raw(href)

    return {
        "href": href,
        "media-type": "application/oscal.catalog+json",
    }


def catalog_document_id(catalog: dict) -> str | None:
    meta = catalog.get("metadata") or {}
    for did in meta.get("document-ids") or []:
        if did.get("identifier"):
            return did["identifier"]
    return None


def profile_document_id(src_meta: dict) -> str | None:
    for did in src_meta.get("document-ids") or []:
        if did.get("identifier"):
            return did["identifier"]
    return None


def creator_party(src_meta: dict) -> dict[str, Any] | None:
    """Prefer party linked as creator; else first organization/person party."""
    parties = {p.get("uuid"): p for p in (src_meta.get("parties") or []) if p.get("uuid")}
    for rp in src_meta.get("responsible-parties") or []:
        if rp.get("role-id") != "creator":
            continue
        for pid in rp.get("party-uuids") or []:
            if pid in parties:
                return dict(parties[pid])
    if parties:
        return dict(next(iter(parties.values())))
    return None


def export_props(src_meta: dict) -> list[dict[str, str]]:
    """Carry authoring props; ensure BSI ns when missing."""
    out: list[dict[str, str]] = []
    for p in src_meta.get("props") or []:
        name = p.get("name")
        value = p.get("value")
        if not name or value is None:
            continue
        ns = p.get("ns") or BSI_NS
        out.append({"name": name, "ns": ns, "value": str(value)})
    return out


def build_export(
    *,
    src_profile: dict,
    cfg: dict,
    catalog: dict,
    catalog_path: Path,
    revision_uuid: str | None = None,
) -> dict[str, Any]:
    src = src_profile.get("profile", src_profile)
    src_meta = src.get("metadata") or {}
    now = utc_now_whole_seconds()

    doc_id = profile_document_id(src_meta)
    if not doc_id:
        raise ValueError(
            "profile.json metadata.document-ids missing — set stable document-id"
        )

    party = creator_party(src_meta)
    if not party:
        raise ValueError(
            "profile.json metadata.parties / creator responsible-party missing"
        )

    props = export_props(src_meta)

    resource_uuid = cfg.get("catalog_resource_uuid") or str(uuid.uuid4())
    cat_doc_id = catalog_document_id(catalog)
    cat_meta = catalog.get("metadata") or {}
    cat_title = cat_meta.get("title") or "Grundschutz++ catalog"
    cat_uuid = catalog.get("uuid")

    resource: dict[str, Any] = {
        "uuid": resource_uuid,
        "title": cat_title,
        "rlinks": [pick_catalog_rlink(src_meta, catalog, catalog_path)],
    }
    if cat_doc_id:
        resource["document-ids"] = [
            {"scheme": DOC_SCHEME, "identifier": cat_doc_id}
        ]
    if cat_uuid:
        resource["props"] = [bsi_prop("catalog_uuid", cat_uuid)]

    extra_resources: list[dict[str, Any]] = []
    for link in src_meta.get("links") or []:
        href = link.get("href")
        if not href or href == resource["rlinks"][0]["href"]:
            continue
        if href.startswith("trestle://"):
            continue
        parsed = urlparse(href)
        if parsed.scheme not in ("http", "https"):
            continue
        extra_resources.append(
            {
                "uuid": str(uuid.uuid4()),
                "title": link.get("text") or href,
                "rlinks": [{"href": href}],
            }
        )

    imports_out = []
    for imp in src.get("imports") or []:
        include = []
        for block in imp.get("include-controls") or []:
            entry = {
                "with-child-controls": block.get("with-child-controls") or "no",
                "with-ids": list(block.get("with-ids") or []),
            }
            include.append(entry)
        out_imp: dict[str, Any] = {"href": f"#{resource_uuid}"}
        if imp.get("include-all") is not None and not include:
            out_imp["include-all"] = imp["include-all"]
        else:
            out_imp["include-controls"] = include
        if imp.get("exclude-controls"):
            out_imp["exclude-controls"] = imp["exclude-controls"]
        imports_out.append(out_imp)

    merge = src.get("merge") or {"as-is": True}
    if "combine" in merge:
        merge = {k: v for k, v in merge.items() if k != "combine"}

    roles = src_meta.get("roles") or [{"id": "creator", "title": "Creator"}]
    responsible = src_meta.get("responsible-parties") or [
        {"role-id": "creator", "party-uuids": [party["uuid"]]}
    ]

    metadata: dict[str, Any] = {
        "title": src_meta.get("title") or cfg.get("title") or "Untitled profile",
        "last-modified": now,
        "version": src_meta.get("version") or now,
        "oscal-version": OSCAL_VERSION,
        "document-ids": [
            {
                "scheme": DOC_SCHEME,
                "identifier": doc_id,
            }
        ],
        "props": props,
        "roles": roles,
        "parties": [party],
        "responsible-parties": responsible,
    }
    if src_meta.get("remarks"):
        metadata["remarks"] = src_meta["remarks"]

    out_profile: dict[str, Any] = {
        "uuid": revision_uuid or str(uuid.uuid4()),
        "metadata": metadata,
        "imports": imports_out,
        "merge": merge,
        "back-matter": {"resources": [resource, *extra_resources]},
    }

    modify = src.get("modify")
    if modify and (modify.get("set-parameters") or modify.get("alters")):
        out_profile["modify"] = modify

    return {"profile": out_profile}


def _collect_control_ids(catalog: dict) -> set[str]:
    ids: set[str] = set()

    def walk(nodes: list | None) -> None:
        for n in nodes or []:
            cid = n.get("id")
            if cid:
                ids.add(cid)
            walk(n.get("controls"))
            walk(n.get("groups"))

    walk(catalog.get("groups"))
    walk(catalog.get("controls"))
    return ids


def _load_catalog_from_href(href: str) -> dict[str, Any]:
    """Load catalog JSON from http(s) URL, file:// URI, or repo-relative path."""
    if href.startswith("file://"):
        path = Path(urlparse(href).path)
        raw = json.loads(path.read_text(encoding="utf-8"))
    elif href.startswith("http://") or href.startswith("https://"):
        with urlopen(href, timeout=120) as resp:  # noqa: S310 — intentional pin fetch
            raw = json.loads(resp.read().decode("utf-8"))
    else:
        path = (REPO_ROOT / href).resolve()
        raw = json.loads(path.read_text(encoding="utf-8"))
    return raw.get("catalog", raw)


def check_export(doc: dict[str, Any]) -> list[str]:
    """Lightweight shape checks (not full NIST/overlay validation)."""
    errs: list[str] = []
    prof = doc.get("profile")
    if not isinstance(prof, dict):
        return ["missing profile root"]

    try:
        u = uuid.UUID(prof.get("uuid", ""))
        if u.version != 4:
            errs.append(f"profile.uuid is UUID version {u.version}, want 4")
    except Exception:
        errs.append("profile.uuid not a valid UUID")

    meta = prof.get("metadata") or {}
    if meta.get("oscal-version") != OSCAL_VERSION:
        errs.append(f"oscal-version is {meta.get('oscal-version')!r}, want {OSCAL_VERSION}")
    lm = meta.get("last-modified") or ""
    if not LAST_MOD_RE.match(lm):
        errs.append(f"last-modified not whole-second UTC Z: {lm!r}")

    dids = meta.get("document-ids") or []
    if len(dids) != 1:
        errs.append(f"document-ids length {len(dids)}, want 1")
    elif dids[0].get("scheme") != DOC_SCHEME:
        errs.append("document-ids.scheme wrong")
    else:
        try:
            du = uuid.UUID(dids[0]["identifier"])
            if du.version != 4:
                errs.append(f"document-id UUID version {du.version}, want 4")
            if str(du) == str(prof.get("uuid")):
                errs.append("profile.uuid must differ from document-id")
        except Exception:
            errs.append("document-id not a UUID")

    if not meta.get("roles") or not meta.get("parties") or not meta.get(
        "responsible-parties"
    ):
        errs.append("creator roles/parties/responsible-parties incomplete")

    props = {p.get("name"): p for p in (meta.get("props") or [])}
    for name in ("chapters-structure", "language"):
        if name not in props:
            errs.append(f"missing metadata prop {name}")
        elif props[name].get("ns") != BSI_NS:
            errs.append(f"prop {name} missing BSI ns")

    merge = prof.get("merge") or {}
    if "combine" in merge:
        errs.append("merge.combine must not be set")
    chapters = (props.get("chapters-structure") or {}).get("value")
    if chapters == "AS-IS" and merge.get("as-is") is not True:
        errs.append("chapters-structure AS-IS but merge.as-is is not true")

    resources = {
        r.get("uuid"): r for r in (prof.get("back-matter") or {}).get("resources") or []
    }
    if not resources:
        errs.append("back-matter.resources empty")

    selected: list[str] = []
    for i, imp in enumerate(prof.get("imports") or []):
        href = imp.get("href") or ""
        if not href.startswith("#"):
            errs.append(f"imports[{i}].href not #uuid: {href!r}")
        else:
            rid = href[1:]
            if rid not in resources:
                errs.append(f"imports[{i}] href #{rid} has no back-matter resource")
        for block in imp.get("include-controls") or []:
            if "matching" in block:
                errs.append(f"imports[{i}] uses matching (forbidden)")
            if not block.get("with-ids"):
                errs.append(f"imports[{i}] include-controls without with-ids")
            else:
                selected.extend(block["with-ids"])

    # with-ids must exist in the catalog the back-matter rlink actually points at
    # (stale human-id pins vs local _uuid selection is a common footgun).
    if selected and resources:
        for imp in prof.get("imports") or []:
            href = imp.get("href") or ""
            if not href.startswith("#"):
                continue
            res = resources.get(href[1:])
            if not res:
                continue
            rlinks = res.get("rlinks") or []
            if not rlinks or not rlinks[0].get("href"):
                errs.append(f"back-matter resource {href} has no rlink.href")
                continue
            cat_href = rlinks[0]["href"]
            try:
                catalog = _load_catalog_from_href(cat_href)
                cat_ids = _collect_control_ids(catalog)
            except Exception as exc:
                errs.append(f"cannot load imported catalog {cat_href!r}: {exc}")
                continue
            missing = [cid for cid in selected if cid not in cat_ids]
            if missing:
                sample = ", ".join(missing[:5])
                more = f" (+{len(missing) - 5} more)" if len(missing) > 5 else ""
                errs.append(
                    f"{len(missing)}/{len(selected)} with-ids missing from imported "
                    f"catalog {cat_href!r}; sample: {sample}{more}. "
                    "Update metadata.links catalog pin to a UUID-id catalog that "
                    "matches local selection (or fix with-ids)."
                )

    return errs


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument(
        "--profile",
        default="gs-plusplus-rhel-host",
        help="Profile directory name under profiles/",
    )
    ap.add_argument(
        "-o",
        "--output",
        type=Path,
        help="Output path (default: exports/sdt/<export_filename>)",
    )
    ap.add_argument(
        "--check",
        action="store_true",
        help="Run shape checks after export (exit 1 on failure)",
    )
    ap.add_argument(
        "--revision-uuid",
        help="Fixed profile.uuid for reproducible tests (default: new UUIDv4)",
    )
    args = ap.parse_args()

    profile_json, cfg_path, _ = profile_paths(args.profile)
    if not profile_json.exists():
        print(f"missing {profile_json}", file=sys.stderr)
        return 1
    if not cfg_path.exists():
        print(
            f"missing {cfg_path} — create sdt-export.json with "
            "catalog_resource_uuid (and optional export_filename)",
            file=sys.stderr,
        )
        return 1

    cfg = load_json(cfg_path)
    if not cfg.get("catalog_resource_uuid"):
        print(
            "sdt-export.json needs catalog_resource_uuid "
            "(stable back-matter resource UUID for #uuid import)",
            file=sys.stderr,
        )
        return 1

    catalog_path = resolve_catalog_path(cfg, profile_json.parent)
    if not catalog_path.exists():
        print(f"missing catalog {catalog_path}", file=sys.stderr)
        return 1

    src = load_json(profile_json)
    catalog_raw = load_json(catalog_path)
    catalog = catalog_raw.get("catalog", catalog_raw)

    try:
        exported = build_export(
            src_profile=src,
            cfg=cfg,
            catalog=catalog,
            catalog_path=catalog_path,
            revision_uuid=args.revision_uuid,
        )
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return 1

    out = args.output
    if out is None:
        filename = cfg.get("export_filename") or f"{args.profile}-profile.json"
        out = REPO_ROOT / "exports" / "sdt" / filename
    out = out if out.is_absolute() else (REPO_ROOT / out)

    write_json(out, exported)
    print(f"wrote {out.relative_to(REPO_ROOT)}")

    src_meta = (src.get("profile") or src).get("metadata") or {}
    party = creator_party(src_meta) or {}
    if not (party.get("email-addresses") or []):
        print(
            "note: party.email-addresses empty — required before BSI submission",
            file=sys.stderr,
        )

    if args.check:
        errs = check_export(exported)
        if errs:
            print("check failed:", file=sys.stderr)
            for e in errs:
                print(f"  - {e}", file=sys.stderr)
            return 1
        print("check ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
