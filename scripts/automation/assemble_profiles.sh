#!/bin/bash
set -eo pipefail

source config.env

# Assemble from OSCAL-id tree only (.by-id symlinks into label files). Assembling
# md_profiles/${PROFILE} would treat label directory names as control ids.
BY_ID="md_profiles/.by-id/${PROFILE}"

version_tag=$1
if [ "${version_tag}" != "" ]; then
	echo "Assembling ${PROFILE} with version ${version_tag}"
	trestle author profile-assemble --markdown "$BY_ID" --output "$PROFILE" --version "$version_tag"
else
	echo "Assembling ${PROFILE}"
	trestle author profile-assemble --markdown "$BY_ID" --output "$PROFILE"
fi
