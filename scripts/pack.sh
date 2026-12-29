#!/usr/bin/env bash
# Builds the archive of a release and its SHA-256, from what is committed.
# Usage: scripts/pack.sh FOLDER   (the version comes from the VERSION file)
set -euo pipefail

out="$(mkdir -p "${1:?folder}" && cd "$1" && pwd)"
cd "$(dirname "${BASH_SOURCE[0]}")/.."

version="$(git show HEAD:VERSION | tr -d '[:space:]')"
[[ "$version" =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]] || { echo "VERSION is not a version: $version" >&2; exit 1; }
name="homelab-platform-$version"

# The example of settings and the files of GitHub are of no use to an installation.
git archive --format=tar --prefix="$name/" HEAD -- . ':!.env.example' ':!.github' ':!.gitignore' | gzip -n >"$out/$name.tar.gz"
cd "$out"
sha256sum "$name.tar.gz" >"$name.tar.gz.sha256"
# The dashboard refuses an unsafe archive: refuse to build one.
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH="$OLDPWD/setup" python3 -c 'import release, sys; print(len(release.unpack(sys.argv[1])), "files")' "$name.tar.gz"
cat "$name.tar.gz.sha256"
