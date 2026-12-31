#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
cp -R native/molecule "$work/"
cd "$work"
unset ANSIBLE_CONFIG ANSIBLE_INVENTORY
export XDG_CACHE_HOME="$work/cache" ANSIBLE_LOCAL_TEMP="$work/tmp"
molecule test
test -f molecule/default/marker.txt
