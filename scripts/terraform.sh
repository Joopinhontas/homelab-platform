#!/usr/bin/env bash
# Terraform in a container, at the version chosen by this project. Nothing is
# installed on this computer.
#
#   scripts/terraform.sh init | plan | apply | destroy
#
# The values come from terraform/terraform.tfvars: ./install.sh --https --token
# writes it.
set -euo pipefail

IMAGE=hashicorp/terraform:1.17.3
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

saved() { # value of a setting of .env
  [ -f "$ROOT/.env" ] || return 0
  sed -n "s/^$1=//p" "$ROOT/.env" | tail -n 1 | sed "s/^['\"]//; s/['\"]\$//"
}

docker=docker
docker info >/dev/null 2>&1 || docker="sudo docker"
socket="$(saved DOCKER_SOCK)" group="$(saved DOCKER_GID)" user="$(saved PUID)" gid="$(saved PGID)"
terminal=()
[ -t 0 ] && [ -t 1 ] && terminal=(-it)

mkdir -p "$ROOT/state/terraform"
exec $docker run --rm ${terminal[@]+"${terminal[@]}"} \
  --user "${user:-$(id -u)}:${gid:-$(id -g)}" --group-add "${group:-0}" \
  --read-only --tmpfs /tmp:size=64m --cap-drop ALL --security-opt no-new-privileges \
  -e HOME=/tmp -e CHECKPOINT_DISABLE=1 \
  -v "${socket:-/var/run/docker.sock}:/var/run/docker.sock" \
  -v "$ROOT/terraform:$ROOT/terraform" -v "$ROOT/state/terraform:$ROOT/state/terraform" \
  -w "$ROOT/terraform" "$IMAGE" "$@"
