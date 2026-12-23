#!/bin/bash
set -eo pipefail

source config.env

# Manual/emergency only. CI never assembles: selection is curated in
# selected-controls.json / profile.json; markdown is generate-only.
# If you must assemble, use the OSCAL-id tree (.by-id). Assembling the label
# tree would treat label directory names as control ids.
BY_ID="md_profiles/.by-id/${PROFILE}"

version_tag=$1
if [ "${version_tag}" != "" ]; then
	echo "Assembling ${PROFILE} with version ${version_tag}"
	trestle author profile-assemble --markdown "$BY_ID" --output "$PROFILE" --version "$version_tag"
else
	echo "Assembling ${PROFILE}"
	trestle author profile-assemble --markdown "$BY_ID" --output "$PROFILE"
fi
