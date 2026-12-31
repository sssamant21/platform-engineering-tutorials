#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
[[ $(uname -s) == Linux && $(uname -m) == x86_64 ]] || exit 2
tools=$(mktemp -d)
trap 'rm -rf -- "$tools"' EXIT
install_lab_cli() {
  local binary=$1 url=$2 checksum=$3
  curl -fsSL --retry 2 --max-time 120 "$url" -o "$tools/$binary.zip"
  echo "$checksum  $tools/$binary.zip" | sha256sum -c -
  unzip -q "$tools/$binary.zip" "$binary" -d "$tools"
}
install_lab_cli terraform https://releases.hashicorp.com/terraform/1.14.4/terraform_1.14.4_linux_amd64.zip 4a24b18865d9419ba7882567cb7429dd1525b3e2029a9e38f612d476ba8c3dea
install_lab_cli tofu https://github.com/opentofu/opentofu/releases/download/v1.11.4/tofu_1.11.4_linux_amd64.zip f3907e96b5a9f2fce311078ca273bcdf1e13980dac150b2549932c26b515c61b
export PATH="$tools:$PATH"
bash run-preflight.sh --native
