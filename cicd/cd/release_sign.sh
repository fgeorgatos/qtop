#!/bin/sh
## Copyright (c) 2026 qtop contributors
## SPDX-License-Identifier: MIT
# make cd-release-sign: sign v<version> on the tip of RELEASE_REPO's develop, or on COMMIT there. Pushes nothing.
# make cd-release (PUSH=1): the same once CI has passed on that commit, then push the tag, which starts the release.
# A tag signed earlier but not pushed yet is verified and pushed as it is.
# cicd/cicd.mk sets REPO (<owner>/<repo>), RELEASE_REPO (its URL), PACKAGE (the importable package) and DIST (its name on PyPI).
set -eu
git fetch -q --no-tags "$RELEASE_REPO" develop
COMMIT="$(git rev-parse "${COMMIT:-FETCH_HEAD}^{commit}")"
git merge-base --is-ancestor "$COMMIT" FETCH_HEAD || { echo "$COMMIT is not in develop, nothing signed"; exit 1; }
VERSION="$(git show "$COMMIT:$PACKAGE/__init__.py" | sed -n 's/^__version__ = "\(.*\)"$/\1/p')"
[ -n "$VERSION" ] || { echo "$COMMIT has no package version, nothing signed"; exit 1; }
TAG="v$VERSION"
SIGNED="$(git rev-parse -q --verify "refs/tags/$TAG^{commit}" || true)"
if [ -n "${PUSH:-}" ]; then
    [ -z "$(git ls-remote "$RELEASE_REPO" "refs/tags/$TAG")" ] || { echo "$TAG is already on $REPO, nothing to do; is the release pull request merged?"; exit 1; }
    [ -z "$SIGNED" ] || [ "$SIGNED" = "$COMMIT" ] || { echo "$TAG exists here on another commit, $SIGNED; nothing pushed"; exit 1; }
    RUNS="$(gh run list -R "$REPO" --commit "$COMMIT" --branch develop --event push --json name,status,conclusion --jq '.[] | "\(.name): \(if .status == "completed" then .conclusion else .status end)"')"
    if [ -z "$RUNS" ] || echo "$RUNS" | grep -v ': success$'; then
        echo "CI has not passed on $COMMIT, nothing signed"
        exit 1
    fi
elif [ -n "$SIGNED" ]; then
    echo "$TAG is already tagged, nothing signed"
    exit 1
fi
echo "$TAG on $(git log -1 --format='%h %s' "$COMMIT")"
[ -z "${CHECK:-}" ] || exit 0
[ -n "$SIGNED" ] || GPG_TTY="$(tty || true)" git tag -s "$TAG" -m "$DIST $VERSION" "$COMMIT"
git tag -v "$TAG"
[ -n "${PUSH:-}" ] || { echo "signed; publish it with: make cd-release"; exit 0; }
git -c credential.helper= -c 'credential.helper=!gh auth git-credential' push "$RELEASE_REPO" "refs/tags/$TAG"
echo "pushed; when the release run ends (about 5 minutes), read the draft, then: make cd-release-finish"
