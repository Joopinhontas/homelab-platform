#!/usr/bin/env bash
# Installs an older version, updates it to this one, then goes back.
# Usage: ARR_USERNAME=... ARR_PASSWORD=... setup/tests/update.sh 1.0.1
# It needs the tag of that version, and a computer without the stack: it is
# installed for real. Only what is committed is tested.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/../.."

from="${1:?older version}"
work="$(mktemp -d "$HOME/update-test.XXXXXX")"  # the installer refuses /tmp
old="$work/old" next=99.0.0
[ -z "$(docker ps -aq --filter name='^dashboard$')" ] || { echo "The stack is already here: nothing was touched." >&2; exit 1; }
trap 'docker rm -f releases >/dev/null 2>&1 || true' EXIT

echo "== Version $from, that looks for its releases on a server of this test"
mkdir -p "$old" "$work/dl/api"
git clone --quiet --no-hardlinks . "$work/source"
commit() { git -c user.name=test -c user.email=test@example.invalid commit --quiet -a -m test; }
(
  cd "$work/source"
  git checkout --quiet --detach
  echo "$next" >VERSION
  commit
  scripts/pack.sh "$work/dl/v$next" >/dev/null
  git checkout --quiet "v$from"
  sed -i -e 's#"https://api\.github\.com/repos/[^"]*"#"http://releases:8000/api"#' -e 's#"https://github\.com/[^"]*"#"http://releases:8000"#' \
    -e 's#parts\.scheme != "https" or parts\.hostname not in HOSTS#parts.hostname != "releases"#' setup/release.py
  [ "$(grep -c 'releases:8000' setup/release.py)" = 2 ]
  commit
  scripts/pack.sh "$work/dl/v$from" >/dev/null
  git archive HEAD | tar x -C "$old"
)
printf '{"tag_name":"v%s","body":"test"}' "$next" >"$work/dl/api/latest"

(cd "$old" && ./install.sh --yes --lang en)
docker run -d --name releases --network arr-stack_default -v "$work/dl:/srv:ro" -w /srv python:3-alpine python -m http.server 8000 >/dev/null

photo() { # what must come back: files of the project, choices, apps and doors
  (
    cd "$old"
    find . -type f ! -path './config/*' ! -path './state/*' ! -path './data/*' ! -name '*.pyc' -print0 | sort -z | xargs -0 sha256sum
    docker ps --format '{{.Names}} {{.Image}} {{.Ports}}' | grep -v '^releases ' | sort
  )
}
doors() { docker ps --format '{{.Names}} {{.Ports}}' | grep -v '^releases ' | sort; }
photo >"$work/before"
doors >"$work/doors"
settings="$(sha256sum "$old/.env")"

echo "== Update to this version"
"$old/install.sh" --update --lang en | tee "$work/said"
if grep -q "files you edited" "$work/said"; then echo "FAIL it took files of the older version for yours"; exit 1; fi
[ "$(cat "$old/VERSION")" = "$next" ] || { echo "FAIL still in version $(cat "$old/VERSION")"; exit 1; }
diff "$work/doors" <(doors) || { echo "FAIL the update added, removed or opened something"; exit 1; }
[ "$settings" = "$(sha256sum "$old/.env")" ] || { echo "FAIL the update changed .env"; exit 1; }
echo "ok   same apps, same doors, same settings"
"$old/setup/tests/e2e.sh"

echo "== Back to version $from"
"$old/install.sh" --undo --lang en
diff "$work/before" <(photo) || { echo "FAIL something did not come back"; exit 1; }
echo "ok   version $from is back, file for file"
"$old/setup/tests/e2e.sh"
