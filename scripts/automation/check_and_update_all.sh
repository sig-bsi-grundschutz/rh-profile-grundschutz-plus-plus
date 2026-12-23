#!/bin/bash
set -eo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"
cd "$ROOT"

# Selection lives in profiles/*/selected-controls.json (+ resolved profile.json).
# Markdown under md_profiles/ is generated from the profile only. Never assemble
# markdown back into profile.json — that round-trip fights curated with-ids.

CHANGES=$(git diff-tree --no-commit-id --name-only -r HEAD)

json_changed=false
catalog_changed=false
alts_changed=false

json1=$"^profiles/"
json2=$"profile\.json$"

alts1=$"^profiles/"
alts2=$"selected-controls\.json$"

cat1=$"^catalogs/"
cat2=$"catalog\.json$"

for val in ${CHANGES}; do
  if [[ $val =~ $json1 && $val =~ $json2 ]]; then
    json_changed=true
  fi

  if [[ $val =~ $alts1 && $val =~ $alts2 ]]; then
    alts_changed=true
  fi

  if [[ $val =~ $cat1 && $val =~ $cat2 ]]; then
    catalog_changed=true
  fi
done

echo "json_changed=$json_changed catalog_changed=$catalog_changed alts_changed=$alts_changed"

# After catalog pin or selection change: refresh with-ids from stable alts.
if [[ $catalog_changed = true || $alts_changed = true ]]; then
  echo "Resolving profile with-ids from selected-controls alt-identifiers..."
  for selected in profiles/*/selected-controls.json; do
    [ -f "$selected" ] || continue
    name=$(basename "$(dirname "$selected")")
    python3 scripts/resolve_profile_alts.py apply --profile "$name"
    json_changed=true
  done
fi

if [[ $json_changed = true ]]; then
  echo "Profile JSON changed; regenerating markdowns..."
  ./scripts/automation/regenerate_profiles.sh
fi

echo "Checking profile with-ids against alt-identifier selection..."
./scripts/automation/check_profile_alts.sh
