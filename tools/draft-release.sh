#!/usr/bin/env bash
# Create a draft GitHub release for the newest version in the changelog.

set -euo pipefail

git fetch --quiet --tags origin main

version="$(git show origin/main:docs/changelog.rst | sed -n 's/^`Release \[\(v[^]]*\)\].*/\1/p' | sed -n 1p)"
if git rev-parse --quiet --verify "refs/tags/$version" >/dev/null; then
	echo "$version is already released. Merge the release pull request first." >&2
	exit 1
fi

# Release the commit that added the version, leaving out anything merged after it.
commit="$(git log -1 --format=%H -S"Release [$version]" origin/main -- docs/changelog.rst)"

gh release create "$version" --draft --title "$version" --target "$commit" --generate-notes
