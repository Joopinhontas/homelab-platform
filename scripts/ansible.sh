#!/usr/bin/env bash
# Ansible in a container, at the version chosen by this project. Nothing is
# installed on this computer: it lives in state/ansible, delete it when you like.
#
#   scripts/ansible.sh --check --diff    shows what would change, changes nothing
#
# To apply for real, use ./install.sh --protect: it prepares a way back first.
set -euo pipefail

IMAGE=python:3.14-alpine
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

apply=0
[ "${1:-}" != --way-back-ready ] || { apply=1; shift; }
case " $* " in
  *" --check "* | *" --prepare "*) ;;
  *)
    if [ "$apply" = 0 ]; then
      echo "Add --check to look without changing anything. To apply: ./install.sh --protect" >&2
      exit 2
    fi
    ;;
esac

docker=docker
docker info >/dev/null 2>&1 || docker="sudo docker"

# One folder per version. Each file must have the fingerprint of requirements.txt.
version="$(sha256sum "$ROOT/ansible/requirements.txt" | cut -c 1-12)"
place="$ROOT/state/ansible/$version"
if [ ! -d "$place" ]; then
  owner="$(stat -c %u:%g "$ROOT")"
  # Nothing installed yet: without this, Docker would create the folder as root.
  [ -d "$ROOT/state" ] || install -d -m 700 -o "${owner%:*}" -g "${owner#*:}" "$ROOT/state"
  $docker run --rm --user "$owner" --cap-drop ALL --security-opt no-new-privileges \
    -e HOME=/tmp -e VERSION="$version" -v "$ROOT/ansible/requirements.txt:/requirements.txt:ro" \
    -v "$ROOT/state:/state" "$IMAGE" sh -ec '
      mkdir -p /state/ansible && cd /state/ansible
      new="$(mktemp -d ./new.XXXXXX)"
      pip install --quiet --no-cache-dir --disable-pip-version-check --root-user-action ignore --no-compile \
        --only-binary :all: --require-hashes --target "$new" -r /requirements.txt
      mv "$new" "$VERSION"' >&2
fi
[ "${1:-}" != --prepare ] || exit 0

options=()
[ -t 1 ] && options+=(-t)
[ "$apply" = 0 ] || options+=(--name arr-ansible)  # so that the way back can stop it
# It needs every right: it changes the settings of the computer itself.
exec $docker run --rm ${options[@]+"${options[@]}"} --privileged --pid=host --network none \
  -e HOME=/tmp -e PYTHONPATH=/opt/ansible -e PYTHONDONTWRITEBYTECODE=1 -e PYTHONWARNINGS=ignore -e ANSIBLE_NOCOWS=1 \
  -v "$place:/opt/ansible:ro" -v "$ROOT/ansible:/work:ro" -w /work "$IMAGE" \
  python -m ansible.cli.playbook -i this-computer.ini playbook.yml "$@"
