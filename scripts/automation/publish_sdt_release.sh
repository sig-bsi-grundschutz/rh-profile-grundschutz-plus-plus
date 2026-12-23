#!/bin/bash
# Export BSI SdT-shaped profile JSON and attach it to the GitHub Release for VERSION_TAG.
# Intended for main release CI after push.sh has created/moved tag v${VERSION_TAG}.
set -eo pipefail

source config.env

if [ -z "${VERSION_TAG}" ]; then
	echo "publish_sdt_release: VERSION_TAG empty — skip (no version bump)"
	exit 0
fi

if [ -z "${GH_TOKEN:-${GITHUB_TOKEN:-}}" ]; then
	echo "publish_sdt_release: GH_TOKEN or GITHUB_TOKEN required" >&2
	exit 1
fi
export GH_TOKEN="${GH_TOKEN:-$GITHUB_TOKEN}"

TAG="v${VERSION_TAG}"
OUT_DIR="exports/sdt"
OUT="${OUT_DIR}/${PROFILE}-profile-${TAG}.json"

echo "publish_sdt_release: export ${PROFILE} → ${OUT}"
mkdir -p "$OUT_DIR"
python3 scripts/export_sdt_profile.py --profile "$PROFILE" --check -o "$OUT"

if ! git rev-parse -q --verify "refs/tags/${TAG}" >/dev/null \
	&& ! git ls-remote --exit-code --tags origin "refs/tags/${TAG}" >/dev/null 2>&1; then
	echo "publish_sdt_release: tag ${TAG} missing locally and on origin" >&2
	exit 1
fi

if gh release view "$TAG" >/dev/null 2>&1; then
	echo "publish_sdt_release: release ${TAG} exists — upload/replace asset"
	gh release upload "$TAG" "$OUT" --clobber
else
	echo "publish_sdt_release: create release ${TAG} with SdT asset"
	gh release create "$TAG" "$OUT" \
		--title "$TAG" \
		--generate-notes \
		--verify-tag
fi

echo "publish_sdt_release: done ${TAG} ← ${OUT}"
