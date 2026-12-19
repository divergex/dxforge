#!/usr/bin/env bash
# Run a workflow's jobs locally with act, in an image with Node, Python and the Docker CLI.
# act skips the publishing steps and never pushes an image (it sets ACT). Needs docker and act.
#
# Usage: scripts/act.sh <pypi|web|image|web-image> [extra act args]
set -euo pipefail

cd "$(dirname "$0")/.."

case "${1:?usage: scripts/act.sh <pypi|web|image|web-image> [act args]}" in
  pypi)      workflow=publish-pypi;      event=release; job=build ;;
  web)       workflow=web;               event=push;    job=check ;;
  image)     workflow=publish-image;     event=release; job=image ;;
  web-image) workflow=publish-web-image; event=release; job=image ;;
  *) echo "unknown workflow: $1" >&2; exit 2 ;;
esac
shift

image=dxforge-act
docker build -q --network host -t "$image" scripts/act >/dev/null

exec act "$event" \
  -e scripts/act/release.json \
  -W ".github/workflows/$workflow.yml" \
  --job "$job" \
  -P "ubuntu-latest=$image" \
  --pull=false \
  --container-options "--security-opt label=disable" \
  "$@"
