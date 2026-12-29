#!/usr/bin/env bash
# Update the version and changelog on a new branch and open the release pull request.

set -euo pipefail

fail() {
	echo "$1" >&2
	exit 1
}

git fetch --quiet --tags origin main
[[ "$(git branch --show-current)" == main ]] || fail "Switch to main first."
[[ -z "$(git status --porcelain --untracked-files=no)" ]] || fail "Commit or stash your changes first."
[[ "$(git rev-parse HEAD)" == "$(git rev-parse origin/main)" ]] || fail "main does not match origin/main."

GITHUB_TOKEN="$(gh auth token)"
export GITHUB_TOKEN

version="$(uv run git-cliff -c pyproject.toml --bumped-version)"
if git rev-parse --quiet --verify "refs/tags/$version" >/dev/null; then
	fail "Nothing to release since $version."
fi

branch="prepare-release-${version#v}"
title="chore: prepare $version release"

git switch --create "$branch"
uv run git-cliff -c pyproject.toml --unreleased --tag "$version" --prepend docs/changelog.rst
uv version --no-sync "${version#v}"
git commit --no-verify -m "$title" docs/changelog.rst pyproject.toml uv.lock
git push --set-upstream origin "$branch"
gh pr create --base main --head "$branch" --title "$title" --body ""
