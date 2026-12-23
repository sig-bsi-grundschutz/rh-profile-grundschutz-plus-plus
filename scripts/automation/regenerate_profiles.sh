#!/bin/bash
set -eo pipefail

source config.env

# Generate into OSCAL-id layout, then move real files to label paths and leave
# .by-id as symlinks (GitHub-friendly browse). See link_profile_by_label.py.
BY_ID="md_profiles/.by-id/${PROFILE}"

echo "Regenerating ${PROFILE} into ${BY_ID}"
trestle author profile-generate --name "$PROFILE" --output "$BY_ID" --force-overwrite

echo "Materializing label tree at md_profiles/${PROFILE} (id paths become symlinks)"
python3 scripts/automation/link_profile_by_label.py --profile "$PROFILE"
