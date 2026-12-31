#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
[[ $(uname -s) == Linux && $(uname -m) == x86_64 ]] || exit 2
tools=$(mktemp -d)
trap 'rm -rf -- "$tools"' EXIT
python3.12 -m venv "$tools/venv"
source "$tools/venv/bin/activate"
python -m pip install -r requirements.txt
python -m pip check
curl -fsSL --retry 2 --max-time 180 https://github.com/pulumi/pulumi/releases/download/v3.283.0/pulumi-v3.283.0-linux-x64.tar.gz -o "$tools/cli.tgz"
echo "4b7eb35ecf9491ef3bb8f61a2c84f28ebdef07b8a04c53140f4550e364039125  $tools/cli.tgz" | sha256sum -c -
tar -xzf "$tools/cli.tgz" -C "$tools"
curl -fsSL --retry 2 --max-time 180 https://github.com/Azure/bicep/releases/download/v0.50.24/bicep-linux-x64 -o "$tools/bicep"
echo "34ed5bae619f0f3ed2a131ea8b297a4a7236ca848ff31118a36732b52885a01f  $tools/bicep" | sha256sum -c -
chmod +x "$tools/bicep"
export PATH="$tools/pulumi:$tools:$PATH"
bash run-preflight.sh --native
