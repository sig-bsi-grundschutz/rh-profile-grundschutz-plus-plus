## compliance-trestle-profile

compliance-trestle repository for agile authoring of profile

Prerequisite: [profile template](https://github.com/IBM/compliance-trestle-template-profile) has been used to create repo for [agile authoring](https://github.com/IBM/compliance-trestle-agile-authoring).

- [view profile markdown](#view-profile-markdown)
- [update profile](#update-profile)
- [CI automation](#ci-automation)

-----

##### CI automation

Scripts under `scripts/automation/` run from GitHub Actions on push. Shared helpers are reused; branch decides the entrypoint.

Control selection source of truth: `profiles/<name>/selected-controls.json` (stable catalog `alt-identifier` UUIDs). OSCAL `with-ids` must match catalog `id` (human or `_<uuid>`) — resolve with:

```bash
python3 scripts/resolve_profile_alts.py export --profile gs-plusplus-rhel-host  # once / after curated with-ids
python3 scripts/resolve_profile_alts.py apply  --profile gs-plusplus-rhel-host  # after catalog pin change
python3 scripts/resolve_profile_alts.py check  --all                             # CI / local
```

SdT-shaped export (does not change trestle `imports` / selection): identity, creator, and BSI props live in `profiles/<name>/profile.json` metadata. Export-only knobs (`catalog_resource_uuid`, `export_filename`) stay in `profiles/<name>/sdt-export.json`. Output under `exports/sdt/` (gitignored):

```bash
python3 scripts/export_sdt_profile.py --profile gs-plusplus-rhel-host --check
```

On each **version bump** on `main`, CI runs that export and attaches `exports/sdt/<profile>-profile-vX.Y.Z.json` to the GitHub Release for tag `vX.Y.Z` (`publish_sdt_release.sh`). No bump → no release asset step.

Selection is curated in `selected-controls.json` / `profile.json`. Markdown is **generate-only** (same idea as the catalog tip repo) — CI never assembles `md_profiles` back into JSON.

Develop CI auto-`apply`s when `catalogs/**/catalog.json` or `selected-controls.json` change, then regenerates markdown and runs `check_profile_alts.sh`.

```mermaid
flowchart TB
  subgraph develop["push → develop · dev-push.yml"]
    direction TB
    d_inst["install_trestle.sh"]
    d_upd["check_and_update_all.sh"]
    d_alts["resolve_profile_alts apply"]
    d_regen["regenerate_profiles.sh"]
    d_chk["check_profile_alts.sh"]
    d_push["push.sh"]
    d_inst --> d_upd
    d_upd -->|"catalog or selected-controls"| d_alts --> d_regen
    d_upd -->|"profiles/**/profile.json"| d_regen
    d_upd --> d_chk --> d_push
  end

  subgraph main["push → main · main-push.yml"]
    direction TB
    m_inst["install_trestle.sh"]
    m_rel["release.sh"]
    m_psr["semantic-release version"]
    m_regen["regenerate_profiles.sh<br/>if md_profiles empty"]
    m_stamp["stamp_profile_version.py"]
    m_push["push.sh<br/>+ move v* tag when VERSION_TAG set"]
    m_sdt["publish_sdt_release.sh<br/>SdT export → GitHub Release asset"]
    m_chk["check_profile.sh"]
    m_down["update_downstream.sh<br/>PR → component-definition develop"]
    m_merge["direct-merge-action<br/>main → develop"]
    m_inst --> m_rel
    m_rel --> m_psr
    m_rel --> m_regen
    m_rel --> m_stamp
    m_rel --> m_push
    m_push -->|"VERSION_TAG set"| m_sdt
    m_push --> m_chk
    m_chk -->|"profile present"| m_down
    m_push --> m_merge
  end
```

| Script | develop | main |
| --- | --- | --- |
| `install_trestle.sh` | yes | yes |
| `check_and_update_all.sh` | entry | — |
| `resolve_profile_alts.py` / `check_profile_alts.sh` | apply on catalog/selection change; check always | — |
| `release.sh` | — | entry |
| `regenerate_profiles.sh` | if JSON changed | if `md_profiles` empty |
| `stamp_profile_version.py` | — | when version bumps |
| `assemble_profiles.sh` | never (manual only) | never (manual only) |
| `push.sh` | Autoupdate commit | Autoupdate + optional tag move |
| `publish_sdt_release.sh` | — | when version bumps (create/upload GH Release + SdT JSON) |
| `check_profile.sh` / `update_downstream.sh` | — | after release |

-----

##### Schema lint

[`.github/workflows/oscal-schema-lint.yml`](.github/workflows/oscal-schema-lint.yml) runs on PRs/pushes that touch profiles, the pinned catalog, or the SdT export script (and on manual dispatch). It builds the SdT-shaped export (`export_sdt_profile.py --check`), then validates **both** `profiles/*/profile.json` and `exports/sdt/*-profile.json` with:

1. **NIST OSCAL** via [`oscal-cli`](https://github.com/metaschema-framework/oscal-cli) (same approach as [BSI-Bund/Stand-der-Technik-Bibliothek#120](https://github.com/BSI-Bund/Stand-der-Technik-Bibliothek/pull/120) and the catalog tip repo)
2. **BSI overlay** via [`check-jsonschema`](https://github.com/python-jsonschema/check-jsonschema) against [`bsi_oscal_overlay_schema.json`](https://github.com/BSI-Bund/Stand-der-Technik-Bibliothek/blob/main/documentation/schemas/bsi_oscal_overlay_schema.json) from upstream `main`

Trestle authoring keeps `trestle://` imports; the export rewrites `#uuid` + back-matter for BSI submission. For NIST lint of authoring JSON, CI rewrites `trestle://` to a local `file://` catalog URI in a temp copy so `oscal-cli` can resolve imports (it cannot follow `trestle://`).

-----

##### view profile markdown

Navigate to `md_profiles/<profile>/`, then descend by human **label** (e.g. `KONF.5/KONF.5.1.md`). Those are the real Markdown files (GitHub shows content). `md_profiles/.by-id/<profile>/` mirrors the same controls under OSCAL `id` as symlinks from trestle generate. Do not hand-edit for selection — change `selected-controls.json` / apply instead. CI never assembles markdown back into `profile.json`.

<details>
<summary>visual</summary>
<img src="drawio/ss.view-markdown.png" width="500" height="600">
</details>

-----

##### update profile

<img src="drawio/update-profile.drawio.png">

Steps to modify the profile repository with an updated profile are given below:

###### 1. navigate to develop branch location of profile in repo.

<details>
<summary>visual</summary>
<img src="drawio/ss.update-profile.drawio.png" width="500" height="600">
</details>

###### 2. copy updated profile to repo.

<details>
<summary>visual</summary>
<img src="drawio/ss.copy-profile.drawio.png" width="500" height="600">
</details>

###### 3. compare & pull request

<details>
<summary>visual</summary>
<img src="drawio/ss.compare-and-pull-request.drawio.png" width="500" height="600">
</details>


###### 4. create pull request

<details>
<summary>visual</summary>
<img src="drawio/ss.create-pull-request.drawio.png" width="500" height="600">
</details>


###### 5. merge pull request

<details>
<summary>visual</summary>
<img src="drawio/ss.merge-pull-request.drawio.png" width="500" height="600">
</details>

###### 6. confirm merge

<details>
<summary>visual</summary>
<img src="drawio/ss.confirm-merge.drawio.png" width="500" height="600">
</details>

-----

##### references

- [documentation: agile authoring](https://github.com/IBM/compliance-trestle-agile-authoring#compliance-trestle-agile-authoring)

______________________________________________________________________

We are a Cloud Native Computing Foundation sandbox project.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="https://www.cncf.io/wp-content/uploads/2022/07/cncf-white-logo.svg">
  <img src="https://www.cncf.io/wp-content/uploads/2022/07/cncf-color-bg.svg" width=300 />
</picture>

The Linux Foundation® (TLF) has registered trademarks and uses trademarks. For a list of TLF trademarks, see [Trademark Usage](https://www.linuxfoundation.org/legal/trademark-usage).

*OSCAL Compass is an independent open source project. It is not affiliated with, endorsed by, or sponsored by the National Institute of Standards and Technology (NIST) or any other government agency.*

*OSCAL Compass was originally contributed by IBM.*
